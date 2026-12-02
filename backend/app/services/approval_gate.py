"""
Server-side hard approval gate for AI-generated modification commits.

Enforces, inside the backend (not the frontend):
  - modification record exists and belongs to the caller's session
  - status is exactly "approved" (pending/rejected/committed/committing rejected)
  - repository URL matches the approved record
  - proposed diff fingerprint (sha256 of preview) matches the approved record
  - target files and change request match when recorded
  - branch matches when both sides specify one
  - duplicate commits / replay are rejected via a "committing" claim state
    transitioned inside a DB transaction before any git operation runs.
"""

import hashlib
import json
from typing import Optional

from sqlalchemy.orm import Session

from app.db.models import ModificationRecord
from app.services import activity_service


class ApprovalGateError(Exception):
    """Raised when the approval gate rejects a commit attempt."""
    def __init__(self, status_code: int, detail: str):
        super().__init__(detail)
        self.status_code = status_code
        self.detail = detail


def preview_digest(preview: Optional[str]) -> Optional[str]:
    """Stable fingerprint of the exact preview payload approved by the user."""
    if preview is None:
        return None
    return hashlib.sha256(preview.encode("utf-8")).hexdigest()


def normalize_repo(url: Optional[str]) -> str:
    u = (url or "").strip().lower()
    for suffix in (".git", "/"):
        while u.endswith(suffix):
            u = u[: -len(suffix)]
    return u


def _norm_text(v: Optional[str]) -> str:
    return (v or "").strip()


def claim_for_commit(
    db: Session,
    *,
    session_id: str,
    modification_id: Optional[str],
    repository_url: str,
    preview: str,
    target_files: Optional[list],
    change_request: Optional[str],
    branch: Optional[str] = None,
) -> ModificationRecord:
    """
    Validate the approved modification and atomically claim it for commit.

    On success the record status becomes "committing" and the DB transaction
    is committed BEFORE any git work happens, so a concurrent or replayed
    request cannot pass the gate twice.
    """
    if not modification_id:
        raise ApprovalGateError(
            400,
            "modification_id is required: commits of AI-generated modifications "
            "must reference an approved modification record",
        )
    if not session_id:
        raise ApprovalGateError(400, "Session required for commit approval check")

    q = db.query(ModificationRecord).filter(
        ModificationRecord.record_id == modification_id
    )
    # Session-scoped lookup: non-admin sessions only see their own records,
    # so a wrong-session id simply does not resolve (no existence leak).
    if not activity_service.is_admin_session(session_id):
        q = q.filter(ModificationRecord.session_id == session_id)
    rec = q.with_for_update().first()
    if not rec:
        raise ApprovalGateError(404, "Modification record not found")

    if rec.status == "committed" or rec.commit_sha:
        raise ApprovalGateError(409, "Modification already committed (duplicate/replay rejected)")
    if rec.status == "committing":
        raise ApprovalGateError(409, "Modification is already being committed")
    if rec.status == "rejected":
        raise ApprovalGateError(409, "Modification was rejected" + (f": {rec.decision_reason}" if rec.decision_reason else ""))
    if rec.status != "approved":
        raise ApprovalGateError(409, "Modification is not approved (status: pending)")

    if normalize_repo(rec.repository_url) != normalize_repo(repository_url):
        raise ApprovalGateError(409, "Repository does not match the approved modification")

    if rec.branch and branch and _norm_text(rec.branch) != _norm_text(branch):
        raise ApprovalGateError(409, "Branch does not match the approved modification")

    approved_hash = rec.diff_hash or ""
    if not approved_hash:
        raise ApprovalGateError(
            409,
            "Approved record has no diff fingerprint; create a new modification "
            "record that includes the proposed changes",
        )
    if preview_digest(preview) != approved_hash:
        raise ApprovalGateError(409, "Proposed changes do not match the approved diff")

    if rec.target_files_json:
        try:
            approved_files = set(json.loads(rec.target_files_json))
        except Exception:
            approved_files = set()
        if approved_files and set(target_files or []) != approved_files:
            raise ApprovalGateError(409, "Target files do not match the approved modification")

    if _norm_text(rec.change_request) and _norm_text(change_request) \
            and _norm_text(rec.change_request) != _norm_text(change_request):
        raise ApprovalGateError(409, "Change request does not match the approved modification")

    # Atomic claim: only one request can move approved -> committing.
    claimed = (
        db.query(ModificationRecord)
        .filter(
            ModificationRecord.id == rec.id,
            ModificationRecord.status == "approved",
        )
        .update({"status": "committing"}, synchronize_session=False)
    )
    db.commit()
    if claimed != 1:
        raise ApprovalGateError(409, "Modification is already being committed")
    db.refresh(rec)
    return rec


def finalize_commit(db: Session, record_id: str, git_sha: Optional[str]) -> None:
    """Mark the claimed record as committed after a successful git commit."""
    rec = db.query(ModificationRecord).filter(
        ModificationRecord.record_id == record_id
    ).first()
    if rec and rec.status == "committing":
        rec.status = "committed"
        rec.commit_sha = git_sha
        db.commit()


def release_claim(db: Session, record_id: str) -> None:
    """Return a claimed record to 'approved' when the git commit fails."""
    rec = db.query(ModificationRecord).filter(
        ModificationRecord.record_id == record_id
    ).first()
    if rec and rec.status == "committing":
        rec.status = "approved"
        db.commit()
