"""Advanced platform APIs: notifications, failures, analytics, health,
AI usage, security trends, approvals, rollback recommendations, intel."""

import json
from typing import Optional
from datetime import datetime, timedelta

from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import func

from app.db import database as _db
from app.db.models import ActivityEvent, Commit, Rollback
from app.services import activity_service
from app.services import repo_intel

router = APIRouter(prefix="/api/advanced", tags=["advanced"])


def _sid(request: Request) -> str:
    return (request.cookies.get("telebot_session")
            or activity_service.request_session_id.get() or "")


def _scoped_query(db, request):
    sid = _sid(request)
    q = db.query(ActivityEvent)
    if not activity_service.is_admin_session(sid):
        if not sid:
            return None
        q = q.filter(ActivityEvent.session_id == sid)
    return q


def _ev(e):
    return {"id": e.id, "event_id": e.event_id, "operation_id": e.operation_id,
            "category": e.category, "event_type": e.event_type, "status": e.status,
            "description": e.description, "repository_name": e.repository_name,
            "repository_url": e.repository_url, "error": e.error,
            "duration_ms": e.duration_ms, "created_at": e.created_at.isoformat() if e.created_at else None}


# ---------- Notifications (derived from activity events) ----------
_NOTIFY_TYPES = ("analysis_failed", "ai_request_failed", "code_modification_failed",
                 "validation_failed", "commit_failed", "rollback_failed", "oauth_failed",
                 "risk_analysis_completed", "commit_created", "rollback_completed")


@router.get("/notifications")
async def notifications(request: Request, unread_only: bool = False, limit: int = 100):
    db = _db.SessionLocal()
    try:
        query = db.query(ActivityEvent).filter(
            ActivityEvent.event_type.in_(_NOTIFY_TYPES))
        sid = _sid(request)
        if not activity_service.is_admin_session(sid):
            if not sid:
                return {"success": True, "notifications": []}
            query = query.filter(ActivityEvent.session_id == sid)
        rows = query.order_by(ActivityEvent.created_at.desc()).limit(min(200, limit)).all()
        # "unread" = events in last 24h not yet seen -> approximate via read-marker param not stored;
        # we expose is_unread = created within 24h for demo usefulness.
        cutoff = datetime.utcnow() - timedelta(hours=24)
        return {"success": True, "notifications": [
            {**_ev(e), "is_unread": e.created_at and e.created_at > cutoff,
             "severity": "error" if e.status == "failure" else "info"}
            for e in rows if not unread_only or (e.created_at and e.created_at > cutoff)]}
    finally:
        db.close()


# ---------- Failure investigation ----------
_ROOT_CAUSES = [
    ("quota", ["quota", "RESOURCE_EXHAUSTED", "429"]),
    ("github_access", ["requires_github_auth", "access_denied", "forbidden", "404"]),
    ("syntax", ["syntax", "SyntaxError", "ast.parse"]),
    ("validation", ["validation", "test", "assert"]),
    ("network", ["timeout", "connection", "network"]),
    ("auth", ["401", "403", "API key", "unauthorized"]),
]


@router.get("/failures")
async def failures(request: Request, limit: int = 50):
    db = _db.SessionLocal()
    try:
        q = db.query(ActivityEvent).filter(ActivityEvent.status == "failure")
        sid = _sid(request)
        if not activity_service.is_admin_session(sid):
            if not sid:
                return {"success": True, "failures": []}
            q = q.filter(ActivityEvent.session_id == sid)
        rows = q.order_by(ActivityEvent.created_at.desc()).limit(min(200, limit)).all()
        out = []
        for e in rows:
            text = f"{e.event_type} {e.error or ''} {e.description}".lower()
            cause = next((c for c, kws in _ROOT_CAUSES if any(k.lower() in text for k in kws)), "unknown")
            # sibling events in same operation = context
            sibs = db.query(ActivityEvent).filter(
                ActivityEvent.operation_id == e.operation_id).count()
            out.append({**_ev(e),
                        "root_cause_category": cause,
                        "root_cause_confidence": "likely" if cause != "unknown" else "unknown",
                        "related_event_count": sibs,
                        "suggestion": {
                            "quota": "Wait for provider quota reset or reduce request size.",
                            "github_access": "Reconnect GitHub or verify app installation on the repo.",
                            "syntax": "Fix syntax errors shown in validation output before retrying.",
                            "validation": "Review failed checks and adjust the change request.",
                            "network": "Retry; check connectivity to external APIs.",
                            "auth": "Provide a valid TELEBOT_API_KEY for protected operations.",
                            "unknown": "Inspect error details and operation timeline.",
                        }.get(cause)})
        return {"success": True, "failures": out}
    finally:
        db.close()


# ---------- Developer analytics ----------
@router.get("/analytics")
async def analytics(request: Request, days: int = 14):
    db = _db.SessionLocal()
    try:
        since = datetime.utcnow() - timedelta(days=min(90, max(1, days)))
        q = db.query(ActivityEvent).filter(ActivityEvent.created_at >= since)
        sid = _sid(request)
        if not activity_service.is_admin_session(sid):
            if not sid:
                return {"success": True, "by_day": [], "by_category": {}}
            q = q.filter(ActivityEvent.session_id == sid)
        rows = q.all()
        by_day = {}
        by_cat = {}
        durs = []
        for e in rows:
            d = e.created_at.date().isoformat() if e.created_at else "unknown"
            by_day[d] = by_day.get(d, 0) + 1
            by_cat[e.category] = by_cat.get(e.category, 0) + 1
            if e.duration_ms:
                durs.append(e.duration_ms)
        return {"success": True, "days": days,
                "total_events": len(rows),
                "by_day": [{"date": k, "count": v} for k, v in sorted(by_day.items())],
                "by_category": by_cat,
                "avg_duration_ms": int(sum(durs) / len(durs)) if durs else None,
                "success_rate": round(sum(1 for e in rows if e.status == "success") / len(rows) * 100, 1) if rows else None}
    finally:
        db.close()


# ---------- AI usage (tokens/cost = Not Available unless provider reports) ----------
@router.get("/ai-usage")
async def ai_usage(request: Request, days: int = 30):
    db = _db.SessionLocal()
    try:
        since = datetime.utcnow() - timedelta(days=min(90, max(1, days)))
        q = db.query(ActivityEvent).filter(
            ActivityEvent.category == "ai", ActivityEvent.created_at >= since)
        sid = _sid(request)
        if not activity_service.is_admin_session(sid):
            if not sid:
                return {"success": True, "requests": 0}
            q = q.filter(ActivityEvent.session_id == sid)
        rows = q.all()
        ok = sum(1 for e in rows if e.status == "success")
        fail = sum(1 for e in rows if e.status == "failure")
        quota = sum(1 for e in rows if e.error and "quota" in e.error.lower())
        durs = [e.duration_ms for e in rows if e.duration_ms]
        return {"success": True, "requests": len(rows), "successful": ok,
                "failed": fail, "quota_errors": quota,
                "avg_duration_ms": int(sum(durs) / len(durs)) if durs else None,
                "token_usage": "Not Available — provider does not report token counts",
                "estimated_cost": "Not Available — no billing metadata"}
    finally:
        db.close()


# ---------- Security trends ----------
@router.get("/security-trends")
async def security_trends(request: Request, days: int = 30):
    db = _db.SessionLocal()
    try:
        since = datetime.utcnow() - timedelta(days=min(90, max(1, days)))
        q = db.query(ActivityEvent).filter(
            ActivityEvent.category == "security", ActivityEvent.created_at >= since)
        sid = _sid(request)
        if not activity_service.is_admin_session(sid):
            if not sid:
                return {"success": True, "events": []}
            q = q.filter(ActivityEvent.session_id == sid)
        rows = q.order_by(ActivityEvent.created_at).all()
        return {"success": True, "events": [_ev(e) for e in rows],
                "note": "Heuristic risk findings — not verified vulnerabilities."}
    finally:
        db.close()


# ---------- Repository health (transparent formula) ----------
@router.get("/health")
async def repo_health(request: Request, repo_url: Optional[str] = None):
    db = _db.SessionLocal()
    try:
        q = db.query(ActivityEvent)
        sid = _sid(request)
        if not activity_service.is_admin_session(sid):
            if not sid:
                return {"success": True, "score": None}
            q = q.filter(ActivityEvent.session_id == sid)
        if repo_url:
            q = q.filter(ActivityEvent.repository_url == repo_url)
        rows = q.all()
        total = len(rows)
        if total == 0:
            return {"success": True, "score": None, "assessment": "insufficient_data",
                    "reason": "No activity recorded for this scope yet.",
                    "note": "A numerical score requires meaningful activity history."}
        succ = sum(1 for e in rows if e.status == "success")
        secs = [e for e in rows if e.category == "security"]
        validations = [e for e in rows if e.category == "validation"]
        val_pass = sum(1 for e in validations if e.status == "success")
        # data sufficiency: need >=5 events AND at least one validation or security signal
        # for a full assessment; otherwise report a limited assessment.
        has_signals = bool(validations or secs)
        assessment = "full" if total >= 5 and has_signals else "limited"
        # transparent weighted score 0-100
        success_component = round(succ / total * 40)
        validation_component = round(val_pass / max(1, len(validations)) * 30) if validations else 15
        security_component = max(0, 30 - min(30, len(secs) * 2))
        score = success_component + validation_component + security_component
        return {"success": True, "score": score, "assessment": assessment,
                "events_analyzed": total,
                "missing_metrics": [m for m, cond in
                    (("validation", not validations), ("security", not secs)) if cond],
                "formula": {
            "operation_success": f"{success_component}/40 (success rate)",
            "validation": f"{validation_component}/30 ({val_pass}/{len(validations)} passed)" if validations else "15/30 (no validation data — neutral)",
            "security": f"{security_component}/30 ({len(secs)} security events)"},
            "note": "Composite of measurable activity signals — not a certified quality metric." +
                    (" Limited assessment: partial data only." if assessment == "limited" else "")}
    finally:
        db.close()


# ---------- Approval workflow (derived view) ----------
@router.get("/approvals")
async def approvals(request: Request):
    """Pending = AI modification completed but no subsequent commit/validation for same repo+session."""
    db = _db.SessionLocal()
    try:
        sid = _sid(request)
        q = db.query(ActivityEvent).filter(ActivityEvent.event_type == "code_modification_completed")
        if not activity_service.is_admin_session(sid):
            if not sid:
                return {"success": True, "pending": [], "approved": [], "rejected": []}
            q = q.filter(ActivityEvent.session_id == sid)
        mods = q.order_by(ActivityEvent.created_at.desc()).limit(50).all()
        pending = []
        for m in mods:
            has_commit = db.query(ActivityEvent).filter(
                ActivityEvent.session_id == m.session_id,
                ActivityEvent.category == "version_control",
                ActivityEvent.status == "success",
                ActivityEvent.created_at > m.created_at).first()
            if not has_commit:
                pending.append(_ev(m))
        return {"success": True, "pending": pending,
                "note": "Approval state is derived from operation history; explicit approve/reject records are tracked via commit/rollback events."}
    finally:
        db.close()


# ---------- Rollback recommendations (rule-based) ----------
@router.get("/rollback-recommendations")
async def rollback_recs(request: Request):
    db = _db.SessionLocal()
    try:
        sid = _sid(request)
        q = db.query(ActivityEvent).filter(ActivityEvent.event_type == "validation_failed")
        if not activity_service.is_admin_session(sid):
            if not sid:
                return {"success": True, "recommendations": []}
            q = q.filter(ActivityEvent.session_id == sid)
        fails = q.order_by(ActivityEvent.created_at.desc()).limit(20).all()
        recs = []
        for f in fails:
            commits = db.query(Commit).filter(Commit.status != "ROLLED_BACK").all()
            recs.append({**_ev(f),
                         "recommendation": "Validation failed after modification — review diff and consider rollback before committing.",
                         "affected_commits": len(commits),
                         "requires_manual_confirmation": True})
        return {"success": True, "recommendations": recs,
                "note": "Recommendations only — rollback is never automatic."}
    finally:
        db.close()


# ---------- Coverage: honest not-measured ----------
@router.get("/coverage")
async def coverage(request: Request):
    return {"success": True, "measured": False,
            "coverage_percentage": "Not Measured — no coverage tool has been run against this repository",
            "note": "TELEBOT does not fabricate coverage numbers."}


# ---------- Comparison ----------
@router.get("/compare")
async def compare(request: Request):
    return {"success": True, "available": False,
            "reason": "Generating multiple AI proposals consumes provider quota; comparison is available only after two or more successful generations for the same request."}


# ---------- Repository intelligence ----------
_INTEL_CACHE = {}
_INTEL_TTL = 300  # seconds




def _github_error_status(e: Exception) -> int:
    """Map GitHubService failures to honest HTTP status codes.
    Private repos without permission surface as 'not found' (404) — GitHub
    deliberately hides their existence, preserving confidentiality."""
    msg = str(e).lower()
    if "not found" in msg or "does not exist" in msg:
        return 404
    if "rate limit" in msg:
        return 429
    if "timeout" in msg:
        return 504
    if "invalid" in msg and "url" in msg:
        return 400
    return 502


def _intel(repo_url: str) -> dict:
    import time
    hit = _INTEL_CACHE.get(repo_url)
    if hit and time.time() - hit[0] < _INTEL_TTL:
        return hit[1]
    data = repo_intel.analyze_repository_intel(repo_url)
    _INTEL_CACHE[repo_url] = (time.time(), data)
    if len(_INTEL_CACHE) > 20:
        _INTEL_CACHE.pop(next(iter(_INTEL_CACHE)))
    return data


@router.get("/intelligence")
async def intelligence(request: Request, repo_url: str):
    if not repo_url or not repo_url.startswith("http"):
        raise HTTPException(status_code=400, detail="Valid repository_url required")
    try:
        intel = _intel(repo_url)
        return {"success": True, **intel}
    except Exception as e:
        raise HTTPException(status_code=_github_error_status(e), detail=f"Intelligence analysis failed: {str(e)[:200]}")


@router.get("/impact")
async def impact(request: Request, repo_url: str, files: str):
    try:
        intel = _intel(repo_url)
        return {"success": True, **repo_intel.impact_analysis(intel, [f.strip() for f in files.split(",") if f.strip()])}
    except Exception as e:
        raise HTTPException(status_code=_github_error_status(e), detail=f"Impact analysis failed: {str(e)[:200]}")


@router.get("/architecture")
async def architecture(request: Request, repo_url: str):
    try:
        intel = _intel(repo_url)
        return {"success": True, "mermaid": repo_intel.mermaid_architecture(intel),
                "stats": {"files": intel["scanned"], "edges": len(intel["edges"]),
                          "cycles": len(intel["cycles"]), "isolated": len(intel["isolated"])}}
    except Exception as e:
        raise HTTPException(status_code=_github_error_status(e), detail=f"Architecture generation failed: {str(e)[:200]}")


@router.get("/review")
async def review(request: Request, repo_url: str, files: Optional[str] = None):
    try:
        intel = _intel(repo_url)
        targets = [f.strip() for f in files.split(",") if f.strip()] if files else None
        return {"success": True, **repo_intel.static_review(intel, targets)}
    except Exception as e:
        raise HTTPException(status_code=_github_error_status(e), detail=f"Review failed: {str(e)[:200]}")


# ---------- ML-assisted risk prediction ----------
@router.get("/ml-risk")
async def ml_risk(request: Request, repo_url: str, files: str = "", change_request: str = ""):
    """ML risk prediction from REAL repo intelligence features.
    Returns heuristic baseline + ML prediction (when model trained)."""
    from app.services import ml_risk as _ml
    from app.services.risk_service import RiskService
    if not repo_url or not repo_url.startswith("http"):
        raise HTTPException(status_code=400, detail="Valid repository_url required")
    try:
        intel = _intel(repo_url)
    except Exception as e:
        raise HTTPException(status_code=_github_error_status(e),
                            detail=f"Intelligence analysis failed: {str(e)[:200]}")
    targets = [f.strip() for f in files.split(",") if f.strip()]
    heuristic = RiskService.assess_change_risk(repo_url, change_request or "update code", targets)
    ml = _ml.predict(intel, targets, change_request or "update code")
    return {"success": True, "heuristic": heuristic, "ml": ml,
            "note": "ML prediction approximates a documented heuristic on real repo features; not a certified risk measure."}


@router.get("/graph")
async def graph(request: Request, repo_url: str, files: str = ""):
    """Interactive dependency graph payload (nodes/edges, impact highlights)."""
    if not repo_url or not repo_url.startswith("http"):
        raise HTTPException(status_code=400, detail="Valid repository_url required")
    try:
        intel = _intel(repo_url)
        targets = [f.strip() for f in files.split(",") if f.strip()]
        # highlight = targets + their reverse dependents (impact)
        impacted = set(targets)
        rev = {}
        for e in intel.get("edges", []):
            rev.setdefault(e["to"], set()).add(e["from"])
        frontier = list(targets)
        while frontier:
            cur = frontier.pop()
            for dep in rev.get(cur, ()):
                if dep not in impacted:
                    impacted.add(dep)
                    frontier.append(dep)
        return {"success": True, **repo_intel.graph_payload(intel, impacted)}
    except Exception as e:
        raise HTTPException(status_code=_github_error_status(e),
                            detail=f"Graph generation failed: {str(e)[:200]}")


@router.get("/path")
async def dep_path(request: Request, repo_url: str, source: str, target: str):
    """Shortest dependency path between two repo files."""
    if not repo_url or not repo_url.startswith("http") or not source or not target:
        raise HTTPException(status_code=400, detail="repo_url, source and target required")
    try:
        intel = _intel(repo_url)
        path = repo_intel.dependency_path(intel, source, target)
        return {"success": True, "path": path,
                "found": path is not None}
    except Exception as e:
        raise HTTPException(status_code=_github_error_status(e),
                            detail=f"Path lookup failed: {str(e)[:200]}")


# ---------- AI code review (LLM via provider chain, static fallback) ----------
_REVIEW_PROMPT = """You are a senior code reviewer. Review the following code and respond ONLY with valid JSON:
{{
  "summary": "2-3 sentence overall assessment",
  "score": <0-100 integer>,
  "findings": [
    {{"severity": "critical|warning|info", "file": "<path>", "line": <int|null>,
      "category": "correctness|maintainability|security|performance|style|error_handling",
      "detail": "what is wrong", "recommendation": "how to fix"}}
  ]
}}
Rules: only report real issues visible in the code; max 15 findings; no fabricated line numbers.

{content}"""


@router.post("/review-ai")
async def review_ai(request: Request):
    """AI code review of repo files and/or a proposed diff.
    Body: {repo_url, files?: [..], diff_text?: str, change_request?: str}"""
    from pydantic import BaseModel
    from typing import List as TList
    from app.services.ai_service import AIService
    from app.services.github import GitHubService
    from app.services import activity_service as _act

    class Body(BaseModel):
        repo_url: str
        files: TList[str] = []
        diff_text: Optional[str] = None
        change_request: Optional[str] = None

    try:
        body = Body(**(await request.json()))
    except Exception:
        raise HTTPException(status_code=422, detail="Invalid request body")
    if not body.repo_url.startswith("http"):
        raise HTTPException(status_code=400, detail="Valid repository_url required")

    sid = _sid(request)
    owner_repo = None
    content_parts = []
    try:
        owner, repo = GitHubService.extract_owner_repo_from_url(body.repo_url)
        owner_repo = f"{owner}/{repo}"
        for fp in (body.files or [])[:5]:
            try:
                src = GitHubService.get_file_content(owner, repo, fp)
                if src:
                    content_parts.append(f"### FILE: {fp}\n```\n{src[:15000]}\n```")
            except Exception:
                continue
    except Exception:
        pass
    if body.diff_text:
        content_parts.insert(0, f"### PROPOSED DIFF\n```diff\n{body.diff_text[:20000]}\n```")
    if body.change_request:
        content_parts.insert(0, f"### CHANGE REQUEST\n{body.change_request}")

    prompt = _REVIEW_PROMPT.replace("{content}", "\n\n".join(content_parts) or "(no content provided)")

    result = None
    review_type = None
    err = None
    try:
        result = AIService.review_code(prompt)
        review_type = "ai_generated"
    except Exception as e:
        err = str(e)[:200]
        # static heuristic fallback — clearly labelled, not AI
        try:
            intel = _intel(body.repo_url)
            st = repo_intel.static_review(intel, body.files or None)
            st["summary"] = "Static analysis fallback (AI providers unavailable)."
            result = st
            review_type = "static_analysis_fallback"
        except Exception as e2:
            raise HTTPException(status_code=502, detail=f"Review failed: {err}; static fallback also failed: {str(e2)[:150]}")

    findings = result.get("findings", [])[:15]
    sev_count = {}
    for f in findings:
        sev_count[f.get("severity", "info")] = sev_count.get(f.get("severity", "info"), 0) + 1
    _act.log_event(category="ai", event_type="ai_review_completed",
                   status="success" if review_type == "ai_generated" else "failure",
                   description=f"AI review ({review_type}): {len(findings)} findings",
                   session_id=sid, repository_url=body.repo_url,
                   error=err if review_type != "ai_generated" else None)
    return {"success": True, "review_type": review_type, "ai_error": err if review_type != "ai_generated" else None,
            "provider": result.get("_provider"), "model": result.get("_model"),
            "score": result.get("score"), "summary": result.get("summary") or result.get("note"),
            "findings": findings, "severity_counts": sev_count,
            "disclaimer": "AI-generated recommendations are advisory, not verified defects." if review_type == "ai_generated"
                          else "Deterministic static checks only — not an AI review."}


# ---------- Explicit modification approval records ----------
@router.post("/modifications")
async def create_modification_record(request: Request):
    """Register an AI modification for approval tracking.
    Body: {repository_url, change_request?, provider?, model?, risk_level?}"""
    from pydantic import BaseModel
    from typing import List as TList
    from app.db.models import ModificationRecord
    from app.services import approval_gate
    import uuid as _uuid

    class Body(BaseModel):
        repository_url: str
        change_request: Optional[str] = None
        provider: Optional[str] = None
        model: Optional[str] = None
        risk_level: Optional[str] = None
        preview: Optional[str] = None
        target_files: Optional[TList[str]] = None
        branch: Optional[str] = None

    try:
        body = Body(**(await request.json()))
    except Exception:
        raise HTTPException(status_code=422, detail="Invalid request body")
    db = _db.SessionLocal()
    try:
        sid = _sid(request)
        if not sid:
            raise HTTPException(status_code=400, detail="Session required")
        # Resolve the repo's default branch server-side when the client did
        # not supply one, so the commit gate can verify branch consistency.
        branch = body.branch
        if not branch:
            try:
                from app.services.github import GitHubService
                owner, repo = GitHubService.extract_owner_repo_from_url(body.repository_url)
                info = GitHubService.get_repository_info(owner, repo)
                branch = info.get("default_branch")
            except Exception:
                branch = None
        rec = ModificationRecord(
            record_id="mod-" + _uuid.uuid4().hex[:12], session_id=sid,
            repository_url=body.repository_url, change_request=body.change_request,
            provider=body.provider, model=body.model, risk_level=body.risk_level,
            status="pending",
            diff_hash=approval_gate.preview_digest(body.preview),
            target_files_json=(json.dumps(body.target_files) if body.target_files is not None else None),
            branch=branch)
        db.add(rec)
        db.commit()
        db.refresh(rec)
        return {"success": True, "record": _mod(rec)}
    finally:
        db.close()


def _mod(r):
    return {"record_id": r.record_id, "session_id": r.session_id,
            "repository_url": r.repository_url, "change_request": r.change_request,
            "provider": r.provider, "model": r.model, "risk_level": r.risk_level,
            "status": r.status, "decision_reason": r.decision_reason,
            "decided_at": r.decided_at.isoformat() if r.decided_at else None,
            "commit_sha": r.commit_sha, "branch": r.branch,
            "target_files": (json.loads(r.target_files_json) if r.target_files_json else None),
            "has_diff_fingerprint": bool(r.diff_hash),
            "created_at": r.created_at.isoformat() if r.created_at else None}


@router.get("/modifications")
async def list_modifications(request: Request, status: Optional[str] = None):
    from app.db.models import ModificationRecord
    db = _db.SessionLocal()
    try:
        sid = _sid(request)
        q = db.query(ModificationRecord)
        if not activity_service.is_admin_session(sid):
            if not sid:
                return {"success": True, "records": []}
            q = q.filter(ModificationRecord.session_id == sid)
        if status:
            q = q.filter(ModificationRecord.status == status)
        rows = q.order_by(ModificationRecord.created_at.desc()).limit(100).all()
        return {"success": True, "records": [_mod(r) for r in rows]}
    finally:
        db.close()


@router.post("/modifications/{record_id}/decision")
async def decide_modification(record_id: str, request: Request):
    """Approve or reject a pending modification. Body: {decision, reason?}"""
    from pydantic import BaseModel
    from app.db.models import ModificationRecord

    class Body(BaseModel):
        decision: str
        reason: Optional[str] = None

    try:
        body = Body(**(await request.json()))
    except Exception:
        raise HTTPException(status_code=422, detail="Invalid request body")
    if body.decision not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="decision must be approve|reject")
    db = _db.SessionLocal()
    try:
        sid = _sid(request)
        q = db.query(ModificationRecord).filter(ModificationRecord.record_id == record_id)
        if not activity_service.is_admin_session(sid):
            if not sid:
                raise HTTPException(status_code=400, detail="Session required")
            q = q.filter(ModificationRecord.session_id == sid)
        rec = q.first()
        if not rec:
            raise HTTPException(status_code=404, detail="Modification record not found")
        if rec.status != "pending":
            raise HTTPException(status_code=409, detail=f"Record already {rec.status}")
        rec.status = "approved" if body.decision == "approve" else "rejected"
        rec.decision_reason = body.reason
        rec.decided_at = datetime.utcnow()
        db.commit()
        _act_event = activity_service.log_event(
            category="version_control",
            event_type="modification_" + rec.status,
            status="success",
            description=f"Modification {rec.status}: {rec.repository_url or ''}",
            session_id=sid, repository_url=rec.repository_url)
        return {"success": True, "record": _mod(rec)}
    finally:
        db.close()


# ---------- Test inventory (real; coverage stays honestly unmeasured) ----------
@router.get("/test-inventory")
async def test_inventory(request: Request, repo_url: str):
    """Real test-file inventory from repo tree. Coverage % remains 'Not Measured'
    unless an actual coverage tool runs — never fabricated."""
    from app.services.github import GitHubService
    if not repo_url or not repo_url.startswith("http"):
        raise HTTPException(status_code=400, detail="Valid repository_url required")
    try:
        owner, repo = GitHubService.extract_owner_repo_from_url(repo_url)
        tree = GitHubService.get_repository_tree(repo_url, max_items=500)
        paths = []
        def collect(nodes, prefix=""):
            for n in nodes or []:
                p = f"{prefix}/{n.get('name','')}" if prefix else n.get("name","")
                if n.get("type") == "file":
                    paths.append(p)
                else:
                    collect(n.get("children"), p)
        collect(tree.get("tree") or [])
        test_files = [p for p in paths if ("test" in p.lower() or p.endswith("_test.py"))
                      and (p.endswith(".py") or p.endswith(".js") or p.endswith(".ts"))]
        # count test functions in up to 8 Python test files (bounded)
        test_count = 0
        scanned = 0
        for tp in test_files[:8]:
            if not tp.endswith(".py"):
                continue
            try:
                src = GitHubService.get_file_content(owner, repo, tp)
                test_count += src.count("def test_")
                scanned += 1
            except Exception:
                continue
        return {"success": True, "test_files": test_files, "test_file_count": len(test_files),
                "test_functions_counted": test_count, "files_scanned": scanned,
                "coverage_percentage": "Not Measured — no coverage tool executed",
                "note": "Inventory is real; coverage requires running the suite under a coverage tool."}
    except Exception as e:
        raise HTTPException(status_code=_github_error_status(e),
                            detail=f"Test inventory failed: {str(e)[:200]}")


# ---------- Reports bundle + CSV export ----------
@router.get("/report")
async def report_bundle(request: Request, days: int = 30):
    """Aggregated report: activity, failures, health, AI usage, security."""
    db = _db.SessionLocal()
    try:
        since = datetime.utcnow() - timedelta(days=min(90, max(1, days)))
        sid = _sid(request)
        q = db.query(ActivityEvent).filter(ActivityEvent.created_at >= since)
        if not activity_service.is_admin_session(sid):
            if not sid:
                return {"success": True, "days": days, "total_events": 0}
            q = q.filter(ActivityEvent.session_id == sid)
        rows = q.all()
        by_day, by_cat, by_status = {}, {}, {}
        for e in rows:
            d = e.created_at.date().isoformat() if e.created_at else "?"
            by_day[d] = by_day.get(d, 0) + 1
            by_cat[e.category] = by_cat.get(e.category, 0) + 1
            by_status[e.status] = by_status.get(e.status, 0) + 1
        return {"success": True, "days": days, "total_events": len(rows),
                "by_day": [{"date": k, "count": v} for k, v in sorted(by_day.items())],
                "by_category": by_cat, "by_status": by_status,
                "generated_at": datetime.utcnow().isoformat()}
    finally:
        db.close()


@router.get("/report.csv")
async def report_csv(request: Request, days: int = 30):
    from fastapi.responses import PlainTextResponse
    db = _db.SessionLocal()
    try:
        since = datetime.utcnow() - timedelta(days=min(90, max(1, days)))
        sid = _sid(request)
        q = db.query(ActivityEvent).filter(ActivityEvent.created_at >= since)
        if not activity_service.is_admin_session(sid):
            if not sid:
                return PlainTextResponse("created_at,event_type,category,status,description\n")
            q = q.filter(ActivityEvent.session_id == sid)
        rows = q.order_by(ActivityEvent.created_at.desc()).limit(5000).all()
        def esc(v):
            return '"' + str(v or "").replace('"', '""') + '"'
        lines = ["created_at,event_type,category,status,repository,description"]
        for e in rows:
            lines.append(",".join(esc(x) for x in [
                e.created_at.isoformat() if e.created_at else "", e.event_type,
                e.category, e.status, e.repository_name, e.description]))
        return PlainTextResponse("\n".join(lines), media_type="text/csv")
    finally:
        db.close()
