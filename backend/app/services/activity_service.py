"""
Central activity logging + user/role service.

- log_event(): persistent ActivityEvent rows (success AND failure).
- operation_id groups related events into one workflow.
- NEVER log secrets/tokens/code contents.
- Users are anonymous TELEBOT sessions; ADMIN role comes only from the
  TELEBOT_ADMIN_SESSION_IDS env allowlist (server-side, never client input).
"""

import os
import json
import uuid
import logging
import contextvars
from datetime import datetime
from typing import Optional

from app.db import database as _db
from app.db.models import ActivityEvent, User, AdminAuditEvent

logger = logging.getLogger(__name__)

# Session id issued by the API middleware for cookie-less requests, so
# endpoint handlers and the Set-Cookie on the response agree on one id.
request_session_id: contextvars.ContextVar = contextvars.ContextVar(
    "telebot_request_session", default=None)

CATEGORIES = {"github", "repository", "ai", "security", "validation",
              "version_control", "telegram", "system"}
STATUSES = {"success", "failure", "running", "pending", "info"}


def _admin_ids() -> set:
    raw = os.getenv("TELEBOT_ADMIN_SESSION_IDS", "")
    return {s.strip() for s in raw.split(",") if s.strip()}


def get_or_create_user(session_id: str) -> Optional[User]:
    """Return the User row for a session, creating it if needed."""
    if not session_id:
        return None
    db = _db.SessionLocal()
    try:
        user = db.query(User).filter(User.session_id == session_id).first()
        if user is None:
            is_admin = session_id in _admin_ids()
            user = User(session_id=session_id, role="ADMIN" if is_admin else "USER")
            db.add(user)
            db.commit()
            db.refresh(user)
        elif user.last_seen_at is None or (
            datetime.utcnow() - user.last_seen_at
        ).total_seconds() > 300:
            user.last_seen_at = datetime.utcnow()
            # env allowlist is authoritative for admin role
            if session_id in _admin_ids() and user.role != "ADMIN":
                user.role = "ADMIN"
            db.commit()
        return user
    except Exception as e:
        logger.warning(f"get_or_create_user failed: {e}")
        db.rollback()
        return None
    finally:
        db.close()


def is_admin_session(session_id: str) -> bool:
    return bool(session_id) and session_id in _admin_ids()


def log_event(*, category: str, event_type: str, status: str = "info",
              description: str, session_id: Optional[str] = None,
              actor: Optional[str] = None, operation_id: Optional[str] = None,
              repository_url: Optional[str] = None, repository_name: Optional[str] = None,
              branch: Optional[str] = None, duration_ms: Optional[int] = None,
              error: Optional[str] = None, related_id: Optional[str] = None,
              metadata: Optional[dict] = None) -> Optional[str]:
    """
    Persist one activity event. Returns operation_id.
    Duplicate (operation_id, event_type, session_id) rows are skipped.
    All failures are swallowed - logging must never break the app.
    """
    try:
        if category not in CATEGORIES:
            category = "system"
        if status not in STATUSES:
            status = "info"
        op_id = operation_id or uuid.uuid4().hex
        db = _db.SessionLocal()
        try:
            exists = db.query(ActivityEvent).filter(
                ActivityEvent.operation_id == op_id,
                ActivityEvent.event_type == event_type,
                ActivityEvent.session_id == (session_id or ""),
            ).first()
            if exists:
                # Upgrade a stuck "running"/"pending" event to its terminal
                # status when the same operation reports completion.
                if exists.status in ("running", "pending") and status in ("success", "failure"):
                    exists.status = status
                    exists.description = (_safe(description, 1000) or exists.description)
                    exists.error = _safe(error, 500)
                    exists.duration_ms = duration_ms
                    db.commit()
                return op_id
            # safe truncation - never store huge payloads or secrets
            def _safe(v, n=500):
                if v is None:
                    return None
                s = str(v)
                return s[:n]
            ev = ActivityEvent(
                event_id=uuid.uuid4().hex,
                operation_id=op_id,
                session_id=session_id or "",
                actor=_safe(actor, 120),
                category=category,
                event_type=event_type,
                status=status,
                description=_safe(description, 1000) or "",
                repository_url=_safe(repository_url, 500),
                repository_name=_safe(repository_name, 200),
                branch=_safe(branch, 100),
                duration_ms=duration_ms,
                error=_safe(error, 500),
                related_id=_safe(related_id, 100),
                metadata_json=json.dumps(metadata)[:2000] if metadata else None,
            )
            db.add(ev)
            db.commit()
            return op_id
        finally:
            db.close()
    except Exception as e:
        logger.warning(f"log_event failed ({event_type}): {e}")
        return None


def log_admin_action(admin_session_id: str, action: str,
                     target: Optional[str] = None,
                     details: Optional[dict] = None) -> None:
    try:
        db = _db.SessionLocal()
        try:
            db.add(AdminAuditEvent(
                admin_session_id=admin_session_id,
                action=action,
                target=target,
                details=json.dumps(details)[:2000] if details else None,
            ))
            db.commit()
        finally:
            db.close()
    except Exception as e:
        logger.warning(f"log_admin_action failed: {e}")
