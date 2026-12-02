"""Dashboard / Activity / Admin APIs for the TELEBOT platform."""

from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse
from sqlalchemy import func

from app.db import database as _db
from app.db.models import ActivityEvent, User, AdminAuditEvent, GitHubCredential
from app.services import activity_service

router = APIRouter(prefix="/api", tags=["dashboard"])


def _sid(request: Request) -> str:
    return (request.cookies.get("telebot_session")
            or activity_service.request_session_id.get() or "")


def _require_admin(request: Request) -> str:
    sid = _sid(request)
    if not activity_service.is_admin_session(sid):
        raise HTTPException(status_code=403, detail="Admin access required")
    return sid


def _event_out(e: ActivityEvent) -> dict:
    return {
        "id": e.id, "event_id": e.event_id, "operation_id": e.operation_id,
        "session_id": e.session_id, "actor": e.actor, "category": e.category,
        "event_type": e.event_type, "status": e.status,
        "description": e.description, "repository_url": e.repository_url,
        "repository_name": e.repository_name, "branch": e.branch,
        "duration_ms": e.duration_ms, "error": e.error,
        "related_id": e.related_id,
        "created_at": e.created_at.isoformat() if e.created_at else None,
    }


@router.get("/activity")
async def api_activity(request: Request, category: Optional[str] = None,
                       status: Optional[str] = None, q: Optional[str] = None,
                       event_type: Optional[str] = None,
                       repository_url: Optional[str] = None,
                       page: int = 1, page_size: int = 50):
    """Paginated activity feed. Non-admin sessions see only their own events."""
    sid = _sid(request)
    admin = activity_service.is_admin_session(sid)
    page = max(1, page)
    page_size = min(200, max(1, page_size))
    db = _db.SessionLocal()
    try:
        query = db.query(ActivityEvent)
        if not admin:
            if not sid:
                return {"success": True, "total": 0, "page": page,
                        "page_size": page_size, "events": []}
            query = query.filter(ActivityEvent.session_id == sid)
        if category:
            query = query.filter(ActivityEvent.category == category)
        if status:
            query = query.filter(ActivityEvent.status == status)
        if repository_url:
            query = query.filter(ActivityEvent.repository_url == repository_url)
        if event_type:
            query = query.filter(ActivityEvent.event_type.like(f"%{event_type}%"))
        if q:
            like = f"%{q}%"
            query = query.filter(
                ActivityEvent.description.like(like)
                | ActivityEvent.event_type.like(like)
                | ActivityEvent.repository_name.like(like))
        total = query.count()
        rows = (query.order_by(ActivityEvent.created_at.desc())
                .offset((page - 1) * page_size).limit(page_size).all())
        return {"success": True, "total": total, "page": page,
                "page_size": page_size, "events": [_event_out(e) for e in rows]}
    finally:
        db.close()


@router.get("/activity/export")
async def api_activity_export(request: Request, category: Optional[str] = None,
                              status: Optional[str] = None, limit: int = 1000):
    sid = _sid(request)
    admin = activity_service.is_admin_session(sid)
    db = _db.SessionLocal()
    try:
        query = db.query(ActivityEvent)
        if not admin:
            if not sid:
                return PlainTextResponse("id,operation_id,category,event_type,status,description,repository_name,created_at\n",
                                         media_type="text/csv",
                                         headers={"Content-Disposition": "attachment; filename=telebot-activity.csv"})
            query = query.filter(ActivityEvent.session_id == sid)
        if category:
            query = query.filter(ActivityEvent.category == category)
        if status:
            query = query.filter(ActivityEvent.status == status)
        rows = query.order_by(ActivityEvent.created_at.desc()).limit(min(5000, limit)).all()
        lines = ["id,operation_id,category,event_type,status,description,repository_name,created_at"]
        for e in rows:
            desc = (e.description or "").replace('"', "'")[:200]
            lines.append(f'{e.id},{e.operation_id},{e.category},{e.event_type},{e.status},'
                         f'"{desc}",{e.repository_name or ""},{e.created_at}')
        return PlainTextResponse("\n".join(lines), media_type="text/csv",
                                 headers={"Content-Disposition":
                                          "attachment; filename=telebot-activity.csv"})
    finally:
        db.close()


@router.get("/activity/{event_id}")
async def api_activity_detail(request: Request, event_id: str):
    sid = _sid(request)
    admin = activity_service.is_admin_session(sid)
    db = _db.SessionLocal()
    try:
        e = db.query(ActivityEvent).filter(ActivityEvent.event_id == event_id).first()
        if e is None:
            raise HTTPException(status_code=404, detail="Event not found")
        if not admin and (not sid or e.session_id != sid):
            raise HTTPException(status_code=404, detail="Event not found")
        # include sibling events of the same operation (journey)
        siblings = (db.query(ActivityEvent)
                    .filter(ActivityEvent.operation_id == e.operation_id)
                    .order_by(ActivityEvent.created_at.asc()).all())
        out = _event_out(e)
        out["operation_events"] = [_event_out(s) for s in siblings]
        return {"success": True, "event": out}
    finally:
        db.close()


@router.get("/stats/overview")
async def api_stats_overview(request: Request):
    """Real DB-backed statistics. Scoped to session unless admin."""
    sid = _sid(request)
    admin = activity_service.is_admin_session(sid)
    db = _db.SessionLocal()
    try:
        scope = [] if admin else ([ActivityEvent.session_id == sid] if sid else [ActivityEvent.id == -1])
        ev = db.query(ActivityEvent)
        for c in scope:
            ev = ev.filter(c)
        total_events = ev.count()
        by_status = dict(db.query(ActivityEvent.status, func.count())
                         .filter(*scope).group_by(ActivityEvent.status).all())
        by_category = dict(db.query(ActivityEvent.category, func.count())
                           .filter(*scope).group_by(ActivityEvent.category).all())
        repos = (db.query(ActivityEvent.repository_name)
                 .filter(ActivityEvent.repository_name.isnot(None), *scope)
                 .distinct().count())
        recent = ev.order_by(ActivityEvent.created_at.desc()).limit(10).all()
        return {"success": True, "admin": admin,
                "total_events": total_events, "by_status": by_status,
                "by_category": by_category, "repositories": repos,
                "recent_events": [_event_out(e) for e in recent]}
    finally:
        db.close()


@router.get("/repos")
async def api_repos(request: Request):
    """Distinct repositories this session has activity for (name + url + counts)."""
    sid = _sid(request)
    admin = activity_service.is_admin_session(sid)
    db = _db.SessionLocal()
    try:
        q = (db.query(ActivityEvent.repository_url, ActivityEvent.repository_name,
                      func.count(ActivityEvent.id))
             .filter(ActivityEvent.repository_url.isnot(None)))
        if not admin:
            if not sid:
                return {"success": True, "repos": []}
            q = q.filter(ActivityEvent.session_id == sid)
        rows = q.group_by(ActivityEvent.repository_url, ActivityEvent.repository_name).all()
        return {"success": True, "repos": [
            {"repository_url": u, "repository_name": n or u, "event_count": c}
            for u, n, c in rows]}
    finally:
        db.close()


@router.get("/admin/me")
async def api_admin_me(request: Request):
    sid = _sid(request)
    return {"is_admin": activity_service.is_admin_session(sid),
            "session": (sid[:8] + "...") if sid else None}


@router.get("/admin/overview")
async def api_admin_overview(request: Request):
    _require_admin(request)
    db = _db.SessionLocal()
    try:
        total_events = db.query(ActivityEvent).count()
        by_status = dict(db.query(ActivityEvent.status, func.count())
                         .group_by(ActivityEvent.status).all())
        users = db.query(User).count()
        creds = db.query(GitHubCredential).filter(GitHubCredential.revoked == False).count()  # noqa: E712
        return {"success": True, "total_events": total_events, "by_status": by_status,
                "users": users, "github_connections": creds}
    finally:
        db.close()


@router.get("/admin/users")
async def api_admin_users(request: Request):
    sid = _require_admin(request)
    db = _db.SessionLocal()
    try:
        rows = db.query(User).order_by(User.created_at.desc()).limit(500).all()
        out = []
        for u in rows:
            ev_count = db.query(ActivityEvent).filter(
                ActivityEvent.session_id == u.session_id).count()
            has_gh = db.query(GitHubCredential).filter(
                GitHubCredential.session_id == u.session_id,
                GitHubCredential.revoked == False).count() > 0  # noqa: E712
            out.append({"id": u.id, "session": u.session_id[:10] + "...",
                        "role": u.role, "disabled": u.disabled,
                        "created_at": u.created_at.isoformat() if u.created_at else None,
                        "last_seen_at": u.last_seen_at.isoformat() if u.last_seen_at else None,
                        "event_count": ev_count, "github_connected": has_gh})
        return {"success": True, "users": out}
    finally:
        db.close()


@router.get("/admin/audit")
async def api_admin_audit(request: Request, limit: int = 200):
    _require_admin(request)
    db = _db.SessionLocal()
    try:
        rows = db.query(AdminAuditEvent).order_by(AdminAuditEvent.created_at.desc()).limit(min(1000, limit)).all()
        return {"success": True, "events": [
            {"id": e.id, "admin": e.admin_session_id[:10] + "...", "action": e.action,
             "target": e.target, "details": e.details,
             "created_at": e.created_at.isoformat() if e.created_at else None}
            for e in rows]}
    finally:
        db.close()


@router.post("/admin/users/{user_id}/disable")
async def api_admin_disable_user(request: Request, user_id: int, disabled: bool = True):
    sid = _require_admin(request)
    activity_service.log_admin_action(sid, "user_disable" if disabled else "user_enable",
                                      target=str(user_id), details={"disabled": disabled})
    db = _db.SessionLocal()
    try:
        u = db.query(User).filter(User.id == user_id).first()
        if u is None:
            raise HTTPException(status_code=404, detail="User not found")
        u.disabled = disabled
        db.commit()
        return {"success": True, "user_id": user_id, "disabled": disabled}
    finally:
        db.close()
