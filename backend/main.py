"""
TeleBot - AI Repository Analysis Assistant
Main FastAPI application entry point
"""

import os
import logging
import time
import hmac
import secrets
from collections import OrderedDict
from typing import Optional, List
from collections import defaultdict
from datetime import datetime, timedelta
from dotenv import load_dotenv

# Load environment variables
load_dotenv()
if not os.getenv("GITHUB_TOKEN") and os.path.exists("backend/.env"):
    load_dotenv("backend/.env")
from fastapi import FastAPI, HTTPException, BackgroundTasks, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, HTMLResponse
from starlette.responses import JSONResponse
from app.schemas.analyze import RepositoryURLRequest, AnalysisResponse, RepositoryAnalysisResponse, RepositoryTreeResponse
from app.schemas.risk import RiskRequest, RiskResponse
from app.schemas.ai import AIRequest, AIResponse
from app.schemas.testing import ValidationRequest, ValidationResponse
from app.schemas.commit import CommitRequest, CommitResponse, RollbackRequest, RollbackResponse, CommitHistoryResponse
from app.schemas.code_modification import CodeModificationRequest, CodeModificationResponse
from app.schemas.telegram import TelegramCommandRequest, TelegramCommandResponse, TelegramBotStatus, TelegramUpdate
from app.services.github import GitHubService
from app.services.risk_service import RiskService
from app.services.ai_service import AIService
from app.services.testing_service import TestingService
from app.services.commit_service import CommitService
from app.services.telegram_service import TelegramService
from app.services import github_auth_service
from app.services import activity_service

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="TeleBot API", description="AI Repository Analysis Assistant")

from app.api_dashboard import router as _dashboard_router
app.include_router(_dashboard_router)
from app.api_advanced import router as _advanced_router
app.include_router(_advanced_router)

# Simple in-memory rate limiter (for production, use Redis or similar)
_rate_limit_store = defaultdict(list)
RATE_LIMIT_REQUESTS = 100  # requests per minute
RATE_LIMIT_WINDOW = 60  # seconds

def check_rate_limit(client_ip: str) -> bool:
    """Check if client has exceeded rate limit"""
    now = datetime.now()
    window_start = now - timedelta(seconds=RATE_LIMIT_WINDOW)

    # Clean old requests
    _rate_limit_store[client_ip] = [
        timestamp for timestamp in _rate_limit_store[client_ip]
        if timestamp > window_start
    ]

    # Check if under limit
    if len(_rate_limit_store[client_ip]) >= RATE_LIMIT_REQUESTS:
        return False

    # Add current request
    _rate_limit_store[client_ip].append(now)

    # Bound memory: periodically drop entries with no recent requests
    if len(_rate_limit_store) > 5000:
        stale = [ip for ip, ts in _rate_limit_store.items() if not ts or ts[-1] <= window_start]
        for ip in stale:
            del _rate_limit_store[ip]

    return True


def _get_api_key() -> Optional[str]:
    """Return the configured API key for protected endpoints (None = auth disabled)."""
    return os.getenv("TELEBOT_API_KEY")


def require_api_key(request: Request) -> None:
    """
    Require a valid API key for sensitive endpoints when TELEBOT_API_KEY
    is configured. Accepts 'X-API-Key' header or 'Authorization: Bearer'.

    When TELEBOT_API_KEY is not set, access is allowed (development mode)
    so existing deployments keep working - set the variable to enforce.
    """
    api_key = _get_api_key()
    if not api_key:
        return

    provided = request.headers.get("X-API-Key", "")
    if not provided:
        auth_header = request.headers.get("Authorization", "")
        if auth_header.startswith("Bearer "):
            provided = auth_header[7:]

    if not provided or not hmac.compare_digest(provided, api_key):
        logger.warning("Rejected request to protected endpoint: invalid or missing API key")
        raise HTTPException(status_code=401, detail="Invalid or missing API key")


# Warn at startup when protections are not configured
if not os.getenv("TELEGRAM_SECRET_TOKEN") and not os.getenv("TELEGRAM_WEBHOOK_SECRET"):
    logger.warning("TELEGRAM_SECRET_TOKEN not set - Telegram webhook endpoints are UNAUTHENTICATED")
if not os.getenv("TELEGRAM_ALLOWED_USER_IDS"):
    logger.warning("TELEGRAM_ALLOWED_USER_IDS not set - any Telegram user can run bot commands")
if not _get_api_key():
    logger.warning("TELEBOT_API_KEY not set - sensitive API endpoints are UNAUTHENTICATED")

# Initialize database schema (idempotent - never drops or alters existing data)
try:
    from app.db.database import engine as _db_engine, Base as _db_Base
    from app.db import models as _db_models  # noqa: F401 - register models on Base.metadata
    _db_Base.metadata.create_all(bind=_db_engine)
    # Additive column migration for modification_records (SQLite has no
    # ALTER via create_all; add missing columns idempotently, never drop).
    from sqlalchemy import inspect as _sa_inspect, text as _sa_text
    _insp = _sa_inspect(_db_engine)
    if "modification_records" in _insp.get_table_names():
        _existing = {c["name"] for c in _insp.get_columns("modification_records")}
        _new_cols = {
            "diff_hash": "VARCHAR(64)",
            "target_files_json": "TEXT",
            "branch": "VARCHAR(200)",
        }
        with _db_engine.begin() as _conn:
            for _col, _ddl in _new_cols.items():
                if _col not in _existing:
                    _conn.execute(_sa_text(f"ALTER TABLE modification_records ADD COLUMN {_col} {_ddl}"))
except Exception as _db_exc:
    logger.error(f"Database initialization failed: {_db_exc}")

# Configure CORS - comma-separated origins via CORS_ORIGINS env var.
# Defaults to local dev origins; production must set the deployed frontend URL.
_cors_origins = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173,http://localhost:3000",
    ).split(",")
    if o.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _session_cookie_samesite() -> str:
    """SameSite for the TELEBOT session cookie.

    'lax' works for same-site dev. Production frontends on a different site
    (e.g. *.vercel.app -> *.onrender.com) require 'none' so the browser sends
    the cookie on credentialed cross-site requests. 'none' requires Secure,
    which is already set for HTTPS requests.
    """
    value = (os.getenv("SESSION_COOKIE_SAMESITE") or "lax").strip().lower()
    return value if value in ("lax", "strict", "none") else "lax"


# Rate limiting middleware - uses the real client IP for every endpoint.
# NOTE: in-memory only; limits reset on restart and do not apply across
# multiple workers/instances. Use a shared store (e.g. Redis) in production.
@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    client_ip = request.client.host if request.client else "unknown"
    if not check_rate_limit(client_ip):
        return JSONResponse(
            status_code=429,
            content={"detail": "Rate limit exceeded. Please try again later."}
        )
    return await call_next(request)


# Public repository read endpoints: when the session has no GitHub App
# credential these must run ANONYMOUSLY (contextvar False) so the deployment
# GITHUB_TOKEN is never used to read private repositories. All other paths
# keep the env-token fallback (Telegram service, tests, trusted API clients).
_PUBLIC_REPO_READ_PATHS = {"/analyze", "/repository/tree"}


# Generic API activity logger: records every API request as an activity
# event (category inferred from path). Semantic events are additionally
# logged by individual endpoints via _log().
_API_CATEGORY_MAP = (
    ("/github/auth", "github"), ("/analyze", "repository"),
    ("/repository/", "repository"), ("/ai/", "ai"), ("/risk/", "security"),
    ("/test/", "validation"), ("/commit/", "version_control"),
    ("/telegram/", "telegram"), ("/api/", "system"), ("/health", "system"),
)


@app.middleware("http")
async def activity_log_middleware(request: Request, call_next):
    path = request.url.path
    skip_log = (request.method == "OPTIONS" or path.startswith("/api/")
                or path in ("/", "/health", "/docs", "/openapi.json"))
    category = next((c for p, c in _API_CATEGORY_MAP if path.startswith(p)), "system")
    # Issue a session id up-front (via contextvar) when the request has no
    # session cookie, so endpoint-level _log() calls and the Set-Cookie below
    # agree on the same id.
    sid = request.cookies.get(github_auth_service.SESSION_COOKIE_NAME, "")
    new_sid = None
    ctx_token = None
    if not sid:
        new_sid = secrets.token_urlsafe(32)
        sid = new_sid
        ctx_token = activity_service.request_session_id.set(sid)
    start = time.time()
    try:
        response = await call_next(request)
    finally:
        if ctx_token is not None:
            activity_service.request_session_id.reset(ctx_token)
    duration_ms = int((time.time() - start) * 1000)
    status = "success" if response.status_code < 400 else "failure"
    try:
        activity_service.get_or_create_user(sid)
        if not skip_log:
            activity_service.log_event(
                category=category, event_type=f"api_{request.method.lower()}_{path.strip('/').replace('/', '_') or 'root'}",
                status=status, session_id=sid or None,
                description=f"{request.method} {path} -> {response.status_code}",
                duration_ms=duration_ms,
                error=None if status == "success" else f"HTTP {response.status_code}",
            )
    except Exception:
        pass
    if new_sid:
        is_https = (
            request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto") == "https"
        )
        response.set_cookie(
            key=github_auth_service.SESSION_COOKIE_NAME,
            value=new_sid,
            max_age=60 * 60 * 24 * 30,
            httponly=True,
            samesite=_session_cookie_samesite(),
            secure=is_https,
            path="/",
        )
    return response


# GitHub user-token middleware: when the request carries a TELEBOT session
# cookie with a stored GitHub App credential, the decrypted user token is
# bound to this request context so GitHubService uses it (instead of the
# deployment GITHUB_TOKEN) for all GitHub API calls in this request.
@app.middleware("http")
async def github_user_token_middleware(request: Request, call_next):
    from app.services import github as _github_service

    session_id = request.cookies.get(github_auth_service.SESSION_COOKIE_NAME, "")
    token = None
    if session_id:
        try:
            token = github_auth_service.get_access_token_for_session(session_id)
        except Exception as exc:
            logger.warning(f"Failed to resolve GitHub credential for session: {exc}")
            token = None

    if token is None and request.url.path in _PUBLIC_REPO_READ_PATHS:
        token = False  # anonymous: suppress deployment-token fallback

    ctx = _github_service.set_request_access_token(token)
    try:
        return await call_next(request)
    finally:
        _github_service.reset_request_access_token(ctx)


def _get_session_id(request: Request) -> str:
    """Return the TELEBOT session id (cookie, or middleware-issued for this request)."""
    return (request.cookies.get(github_auth_service.SESSION_COOKIE_NAME)
            or activity_service.request_session_id.get() or "")


def _log(request: Request, category: str, event_type: str, status: str,
         description: str, operation_id: Optional[str] = None, **kw):
    """Persist an activity event for this request's session. Never raises."""
    sid = _get_session_id(request)
    try:
        activity_service.get_or_create_user(sid)
    except Exception:
        pass
    return activity_service.log_event(
        category=category, event_type=event_type, status=status,
        description=description, session_id=sid or None,
        operation_id=operation_id, **kw)


def _require_admin(request: Request) -> str:
    """Return session_id if admin, else raise 403. Admin = env allowlist only."""
    sid = _get_session_id(request)
    if not activity_service.is_admin_session(sid):
        raise HTTPException(status_code=403, detail="Admin access required")
    return sid


def _ensure_session_id(request: Request, response: Response) -> str:
    """
    Return the existing session id or create a new one and set it as an
    HttpOnly, SameSite=Lax cookie. Secure flag is set only for HTTPS requests
    so the flow also works on http://localhost during development.
    """
    session_id = _get_session_id(request)
    if session_id:
        return session_id

    session_id = secrets.token_urlsafe(32)
    is_https = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto") == "https"
    )
    response.set_cookie(
        key=github_auth_service.SESSION_COOKIE_NAME,
        value=session_id,
        max_age=60 * 60 * 24 * 30,  # 30 days
        httponly=True,
        samesite=_session_cookie_samesite(),
        secure=is_https,
        path="/",
    )
    return session_id


@app.get("/")
async def root():
    return {"message": "TeleBot API is running"}


@app.get("/health")
async def health():
    return {"status": "healthy"}


def _repo_not_found_response(error: ValueError, http_request: Request) -> HTTPException:
    """
    Build a 404 response for missing/inaccessible repositories.
    When the session has no GitHub credential, flag requires_github_auth so
    the frontend can offer the contextual 'Connect GitHub' flow. When a
    credential exists, the repo is genuinely inaccessible to that account.
    """
    has_credential = bool(
        github_auth_service.get_access_token_for_session(_get_session_id(http_request))
    )
    return HTTPException(
        status_code=404,
        detail={
            "message": str(error),
            "requires_github_auth": not has_credential,
        },
    )


@app.post("/analyze", response_model=RepositoryAnalysisResponse)
async def analyze_repository(request: RepositoryURLRequest, http_request: Request):
    """
    Analyze a GitHub repository

    Accepts a GitHub repository URL and returns repository information
    including statistics and file tree.
    """
    logger.info(f"Received analyze request for: {request.repo_url}")
    _log(http_request, "repository", "analysis_requested", "running",
         f"Analysis requested for {request.repo_url}",
         repository_url=request.repo_url)

    try:
        # Call GitHubService to analyze the repository
        analysis_data = GitHubService.analyze_repository(request.repo_url)
        _log(http_request, "repository", "analysis_completed", "success",
             f"Analysis completed for {analysis_data.get('repository_name')}",
             repository_url=request.repo_url,
             repository_name=analysis_data.get("repository_name"))

        response = RepositoryAnalysisResponse(
            success=True,
            repository_name=analysis_data.get("repository_name"),
            repository_url=analysis_data.get("repository_url"),
            languages=analysis_data.get("languages", []),
            frameworks=analysis_data.get("frameworks", []),
            dependencies_count=analysis_data.get("dependencies_count", 0),
            file_count=analysis_data.get("file_count", 0),
            risk_score=analysis_data.get("risk_score", 0),
            summary=analysis_data.get("summary")
        )

        logger.info(f"Successfully analyzed repository: {analysis_data.get('repository_name')}")
        return response

    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        if "not found" in str(e).lower():
            _log(http_request, "repository", "analysis_failed", "failure",
                 f"Analysis failed for {request.repo_url}: {e}",
                 repository_url=request.repo_url, error=str(e)[:300])
            raise _repo_not_found_response(e, http_request)
        _log(http_request, "repository", "analysis_failed", "failure",
             f"Analysis failed for {request.repo_url}: {e}",
             repository_url=request.repo_url, error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Internal server error: {str(e)}")
        _log(http_request, "repository", "analysis_failed", "failure",
             f"Analysis error for {request.repo_url}: {e}",
             repository_url=request.repo_url, error=str(e)[:300])
        raise HTTPException(status_code=500, detail=f"Failed to analyze repository: {str(e)}")


@app.post("/repository/tree", response_model=RepositoryTreeResponse)
async def get_repository_tree(request: RepositoryURLRequest, http_request: Request):
    """
    Get repository file tree structure

    Accepts a GitHub repository URL and returns the nested file tree structure.
    """
    logger.info(f"Received repository tree request for: {request.repo_url}")

    try:
        # Call GitHubService to get the repository tree
        tree_data = GitHubService.get_repository_tree(request.repo_url)

        response = RepositoryTreeResponse(
            success=True,
            repository_name=tree_data.get("repository_name"),
            tree=tree_data.get("tree", [])
        )

        logger.info(f"Successfully fetched repository tree for: {tree_data.get('repository_name')}")
        return response

    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        if "not found" in str(e).lower():
            raise _repo_not_found_response(e, http_request)
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Internal server error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to fetch repository tree: {str(e)}")


@app.post("/risk/analyze", response_model=RiskResponse)
async def analyze_risk(request: RiskRequest, http_request: Request):
    """
    Analyze risk of a code change

    Accepts a repository URL, change request description, and affected files
    to assess the risk level and provide recommendations.
    """
    logger.info(f"Received risk analysis request for: {request.repository_url}")
    logger.info(f"Change request: {request.change_request}")
    logger.info(f"Affected files: {len(request.affected_files) if request.affected_files else 0}")
    _log(http_request, "security", "risk_analysis_started", "running",
         f"Risk analysis for {request.repository_url}",
         repository_url=request.repository_url)

    try:
        # Call RiskService to assess the change risk
        risk_report = RiskService.assess_change_risk(
            repository_url=request.repository_url,
            change_request=request.change_request,
            affected_files=request.affected_files if request.affected_files else []
        )

        response = RiskResponse(
            success=True,
            risk_level=risk_report["risk_level"],
            risk_score=risk_report["risk_score"],
            affected_files_count=risk_report["affected_files_count"],
            recommendation=risk_report["recommendation"],
            reasons=risk_report["reasons"]
        )

        logger.info(f"Successfully analyzed risk: {risk_report['risk_level']} (score: {risk_report['risk_score']})")
        _log(http_request, "security", "risk_analysis_completed", "success",
             f"Risk {risk_report['risk_level']} (score {risk_report['risk_score']})",
             repository_url=request.repository_url)
        return response

    except ValueError as e:
        _log(http_request, "security", "risk_analysis_failed", "failure",
             f"Risk analysis failed: {e}", repository_url=request.repository_url, error=str(e)[:300])
        logger.error(f"Validation error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        _log(http_request, "security", "risk_analysis_failed", "failure",
             f"Risk analysis failed: {e}", repository_url=request.repository_url, error=str(e)[:300])
        logger.error(f"Internal server error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to analyze risk: {str(e)}")


@app.post("/ai/modify", response_model=AIResponse)
async def analyze_ai_modification(request: AIRequest, http_request: Request):
    """
    Analyze AI code modification request

    Accepts a repository URL and change request description to identify
    target files and generate modification suggestions.
    Protected by API key when TELEBOT_API_KEY is configured.
    """
    require_api_key(http_request)

    logger.info(f"Received AI modification request for: {request.repository_url}")
    logger.info(f"Change request: {request.change_request}")
    _log(http_request, "ai", "ai_request_started", "running",
         f"AI modification requested for {request.repository_url}",
         repository_url=request.repository_url)

    try:
        # Call AIService to analyze the modification
        ai_analysis = AIService.analyze_modification(
            repository_url=request.repository_url,
            change_request=request.change_request
        )

        response = AIResponse(
            success=True,
            target_files=ai_analysis["target_files"],
            modification_summary=ai_analysis["modification_summary"],
            preview=ai_analysis["preview"],
            status=ai_analysis["status"],
            provider=ai_analysis.get("provider"),
            model=ai_analysis.get("model"),
            fallback_used=ai_analysis.get("fallback_used"),
            blast_radius=ai_analysis.get("blast_radius")
        )

        logger.info(f"Successfully analyzed AI modification: {ai_analysis['status']}")
        logger.info(f"Target files: {ai_analysis['target_files']}")
        _log(http_request, "ai", "ai_request_completed", "success",
             f"AI analysis completed: {ai_analysis['status']}",
             repository_url=request.repository_url)
        return response

    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        _log(http_request, "ai", "ai_request_failed", "failure",
             f"AI modification failed: {e}", repository_url=request.repository_url, error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        _log(http_request, "ai", "ai_request_failed", "failure",
             f"AI modification failed: {e}", repository_url=request.repository_url, error=str(e)[:300])
        logger.error(f"Internal server error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to analyze AI modification: {str(e)}")


@app.post("/test/validate", response_model=ValidationResponse)
async def validate_testing(request: ValidationRequest, http_request: Request):
    """
    Validate code changes before implementation

    Accepts target files, risk level, and preview to run automated
    syntax and validation checks. Syntax validation is performed on
    the preview code using Python's ast.parse().
    """
    logger.info(f"Received validation request for {len(request.target_files)} files")
    logger.info(f"Risk level: {request.risk_level}")
    logger.info(f"Preview length: {len(request.preview)} characters")
    _log(http_request, "validation", "validation_started", "running",
         f"Validation for {len(request.target_files)} files")

    try:
        # Call TestingService to validate the change
        validation_result = TestingService.validate_change(
            target_files=request.target_files,
            risk_level=request.risk_level,
            preview=request.preview
        )

        # Set success to False if either check failed
        success = (
            validation_result["syntax_check"] == "PASS" and
            validation_result["validation_check"] == "PASS"
        )

        from app.services import sandbox_runner
        runtime = sandbox_runner.run_runtime_validation(
            request.target_files or [], request.preview or "")
        static_val = {
            "status": "pass" if validation_result["syntax_check"] == "PASS" else "fail",
            "syntax_valid": validation_result["syntax_check"] == "PASS",
            "signature_changes": None,
            "warnings": validation_result.get("issues", [])[:10],
        }
        runtime_val = {
            "status": runtime["status"],
            "command": runtime["command"],
            "exit_code": runtime["exit_code"],
            "duration_ms": runtime["duration_ms"],
            "stdout": runtime["stdout"],
            "stderr": runtime["stderr"],
            "skip_reason": runtime["skip_reason"],
        }
        response = ValidationResponse(
            success=success,
            syntax_check=validation_result["syntax_check"],
            validation_check=validation_result["validation_check"],
            overall_status=validation_result["overall_status"],
            recommendation=validation_result["recommendation"],
            issues=validation_result["issues"],
            static_validation=static_val,
            runtime_validation=runtime_val
        )

        logger.info(f"Successfully validated change: {validation_result['overall_status']}")
        logger.info(f"Syntax check: {validation_result['syntax_check']}")
        logger.info(f"Validation check: {validation_result['validation_check']}")
        logger.info(f"Success: {success}")
        _log(http_request, "validation", "validation_completed" if success else "validation_failed",
             "success" if success else "failure",
             f"Validation {validation_result['overall_status']}")
        return response

    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        _log(http_request, "validation", "validation_failed", "failure",
             f"Validation error: {e}", error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        _log(http_request, "validation", "validation_failed", "failure",
             f"Validation error: {e}", error=str(e)[:300])
        logger.error(f"Internal server error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to validate change: {str(e)}")


@app.post("/commit/create", response_model=CommitResponse)
async def create_commit(request: CommitRequest, http_request: Request):
    """
    Create a new Git commit

    Accepts repository URL, change request, target files, risk level,
    preview (JSON with file changes), and validation status to create
    a real Git commit. Push to GitHub requires explicit approval.
    Protected by API key when TELEBOT_API_KEY is configured.
    """
    require_api_key(http_request)

    # ---- Server-side hard approval gate (runs before any git operation) ----
    from app.services import approval_gate
    from app.db.database import SessionLocal as _GateSessionLocal

    _gate_db = _GateSessionLocal()
    _gate_rec = None
    try:
        _gate_rec = approval_gate.claim_for_commit(
            _gate_db,
            session_id=_get_session_id(http_request),
            modification_id=request.modification_id,
            repository_url=request.repository_url,
            preview=request.preview,
            target_files=request.target_files,
            change_request=request.change_request,
            branch=request.branch,
        )
    except approval_gate.ApprovalGateError as _gate_exc:
        _log(http_request, "version_control", "commit_rejected", "failure",
             f"Commit rejected by approval gate: {_gate_exc.detail}",
             repository_url=request.repository_url, error=_gate_exc.detail[:300])
        raise HTTPException(status_code=_gate_exc.status_code, detail=_gate_exc.detail)
    finally:
        if _gate_rec is None:
            _gate_db.close()

    logger.info(f"Received commit creation request for: {request.repository_url}")
    logger.info(f"Change request: {request.change_request}")
    logger.info(f"Target files: {len(request.target_files)}")
    logger.info(f"Risk level: {request.risk_level}")
    logger.info(f"Validation status: {request.validation_status}")
    logger.info(f"Push to GitHub: {request.push_to_github}")
    _log(http_request, "version_control", "commit_requested", "running",
         f"Commit requested for {request.repository_url}",
         repository_url=request.repository_url)

    try:
        # Call CommitService to create the commit
        commit_result = CommitService.create_commit(
            repository_url=request.repository_url,
            change_request=request.change_request,
            target_files=request.target_files,
            risk_level=request.risk_level,
            preview=request.preview,
            validation_status=request.validation_status,
            push_to_github=request.push_to_github
        )

        response = CommitResponse(
            success=True,
            commit_id=commit_result["commit_id"],
            git_sha=commit_result["git_sha"],
            timestamp=commit_result["timestamp"],
            status=commit_result["status"],
            branch=commit_result.get("branch"),
            message=commit_result["message"],
            pushed=commit_result["pushed"],
            duplicate=commit_result.get("duplicate", False)
        )

        logger.info(f"Successfully created commit: {commit_result['commit_id']} (Git SHA: {commit_result['git_sha']})")
        _log(http_request, "version_control", "commit_created", "success",
             f"Commit {commit_result['commit_id']} created",
             repository_url=request.repository_url, related_id=commit_result['commit_id'])

        approval_gate.finalize_commit(_gate_db, _gate_rec.record_id, commit_result.get("git_sha"))
        _gate_db.close()
        return response

    except ValueError as e:
        approval_gate.release_claim(_gate_db, _gate_rec.record_id)
        _gate_db.close()
        logger.error(f"Validation error: {str(e)}")
        _log(http_request, "version_control", "commit_failed", "failure",
             f"Commit failed: {e}", repository_url=request.repository_url, error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))
    except HTTPException:
        approval_gate.release_claim(_gate_db, _gate_rec.record_id)
        _gate_db.close()
        raise
    except Exception as e:
        approval_gate.release_claim(_gate_db, _gate_rec.record_id)
        _gate_db.close()
        _log(http_request, "version_control", "commit_failed", "failure",
             f"Commit failed: {e}", repository_url=request.repository_url, error=str(e)[:300])
        logger.error(f"Internal server error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to create commit: {str(e)}")


@app.get("/commit/history", response_model=CommitHistoryResponse)
async def get_commit_history(http_request: Request):
    """
    Get commit history

    Returns the complete commit history in reverse chronological order.
    Protected by API key when TELEBOT_API_KEY is configured.
    """
    require_api_key(http_request)

    logger.info("Received commit history request")

    try:
        # Call CommitService to get commit history
        history_result = CommitService.get_commit_history()

        response = CommitHistoryResponse(
            success=True,
            commits=history_result["commits"],
            total_count=history_result["total_count"]
        )

        logger.info(f"Successfully retrieved {history_result['total_count']} commits")
        return response

    except Exception as e:
        logger.error(f"Internal server error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve commit history: {str(e)}")


@app.post("/commit/rollback", response_model=RollbackResponse)
async def rollback_commit(request: RollbackRequest, http_request: Request):
    """
    Rollback to a specific commit using Git revert

    Accepts a commit ID to rollback to and performs a real Git revert.
    Push to GitHub requires explicit approval.
    Protected by API key when TELEBOT_API_KEY is configured.
    """
    require_api_key(http_request)

    logger.info(f"Received rollback request for commit: {request.commit_id}")
    logger.info(f"Push to GitHub: {request.push_to_github}")
    _log(http_request, "version_control", "rollback_requested", "running",
         f"Rollback requested for commit {request.commit_id}")

    try:
        # Call CommitService to perform rollback
        rollback_result = CommitService.rollback_commit(
            commit_id=request.commit_id,
            push_to_github=request.push_to_github
        )

        response = RollbackResponse(
            success=True,
            rollback_commit_id=rollback_result["rollback_commit_id"],
            git_sha=rollback_result["git_sha"],
            original_commit_id=rollback_result["original_commit_id"],
            original_git_sha=rollback_result["original_git_sha"],
            timestamp=rollback_result["timestamp"],
            status=rollback_result["status"],
            branch=rollback_result.get("branch"),
            message=rollback_result["message"],
            pushed=rollback_result["pushed"]
        )

        logger.info(f"Successfully rolled back to commit: {rollback_result['original_commit_id']}")
        logger.info(f"Rollback commit ID: {rollback_result['rollback_commit_id']} (Git SHA: {rollback_result['git_sha']})")
        _log(http_request, "version_control", "rollback_completed", "success",
             f"Rollback to {rollback_result['original_commit_id']} completed",
             related_id=rollback_result['rollback_commit_id'])
        return response

    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        _log(http_request, "version_control", "rollback_failed", "failure",
             f"Rollback failed: {e}", error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        _log(http_request, "version_control", "rollback_failed", "failure",
             f"Rollback failed: {e}", error=str(e)[:300])
        logger.error(f"Internal server error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to rollback commit: {str(e)}")


@app.post("/repository/modify", response_model=CodeModificationResponse)
async def modify_code(request: CodeModificationRequest, http_request: Request):
    """
    Generate AI code modifications with diff preview

    Accepts repository URL, change request, and target files to generate
    code changes, diff preview, and risk assessment.
    Protected by API key when TELEBOT_API_KEY is configured.
    """
    require_api_key(http_request)

    logger.info(f"Received code modification request for: {request.repository_url}")
    logger.info(f"Change request: {request.change_request}")
    logger.info(f"Target files: {len(request.target_files)}")
    _log(http_request, "ai", "code_modification_requested", "running",
         f"Code modification requested for {request.repository_url}",
         repository_url=request.repository_url)

    try:
        # Call AIService to generate code modifications
        modification_result = AIService.generate_code_modification(
            repository_url=request.repository_url,
            change_request=request.change_request,
            target_files=request.target_files
        )

        response = CodeModificationResponse(
            success=True,
            risk_level=modification_result["risk_level"],
            files_modified=modification_result["files_modified"],
            preview=modification_result["preview"],
            modification_summary=modification_result["modification_summary"],
            recommendations=modification_result["recommendations"],
            all_changes=modification_result.get("all_changes", []),
            syntax_issues=modification_result.get("syntax_issues", []),
            provider=modification_result.get("provider"),
            model=modification_result.get("model"),
            fallback_used=modification_result.get("fallback_used"),
            attempt_count=modification_result.get("attempt_count"),
            repair_history=modification_result.get("repair_history"),
            signature_changes=modification_result.get("signature_changes"),
            impact_analysis=modification_result.get("impact_analysis")
        )

        logger.info(f"Successfully generated code modifications: {modification_result['risk_level']}")
        logger.info(f"Files modified: {modification_result['files_modified']}")
        _log(http_request, "ai", "code_modification_completed", "success",
             f"Code modification generated ({modification_result['risk_level']} risk)",
             repository_url=request.repository_url)
        return response

    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        _log(http_request, "ai", "code_modification_failed", "failure",
             f"Code modification failed: {e}", repository_url=request.repository_url, error=str(e)[:300])
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        _log(http_request, "ai", "code_modification_failed", "failure",
             f"Code modification failed: {e}", repository_url=request.repository_url, error=str(e)[:300])
        logger.error(f"Internal server error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to generate code modifications: {str(e)}")


# ---------------------------------------------------------------------------
# GitHub App user authorization (connect private repositories)
# ---------------------------------------------------------------------------

@app.get("/benchmark/latest")
async def benchmark_latest(http_request: Request):
    """Return the latest BENCHMARK_REPORT.md content (read-only)."""
    require_api_key(http_request)
    from pathlib import Path
    report = Path(__file__).resolve().parents[1] / "BENCHMARK_REPORT.md"
    if not report.exists():
        return {"success": False, "error": "No benchmark report found"}
    return {"success": True, "content": report.read_text(encoding="utf-8")[:20000]}

@app.get("/healthz")
async def healthz():
    from app.db import database as _db
    return {"status": "ok", "db": str(_db.engine.url)}


@app.get("/github/auth/config")
async def github_auth_config():
    """Whether GitHub App user authorization is configured on this server."""
    return {"enabled": github_auth_service.is_configured()}


@app.post("/github/auth/start")
async def github_auth_start(request: RepositoryURLRequest, http_request: Request, response: Response):
    """
    Start the GitHub App user-authorization flow for a repository.

    Creates a single-use OAuth state (bound to the TELEBOT session cookie)
    and returns the official github.com authorize URL. The frontend should
    redirect the user's browser to it.
    """
    if not github_auth_service.is_configured():
        raise HTTPException(status_code=503, detail="GitHub App authentication is not configured on this server")

    session_id = _ensure_session_id(http_request, response)
    try:
        authorize_url = github_auth_service.create_authorization(session_id, request.repo_url)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    _log(http_request, "github", "oauth_started", "info",
         f"GitHub OAuth started for {request.repo_url}",
         repository_url=request.repo_url)
    return {"authorize_url": authorize_url}


@app.get("/github/auth/callback")
async def github_auth_callback(
    http_request: Request,
    code: Optional[str] = None,
    state: Optional[str] = None,
    error: Optional[str] = None,
):
    """
    OAuth callback from GitHub. Validates state/PKCE/session binding,
    exchanges the code server-side, verifies repository access, stores the
    token encrypted, then redirects back to the frontend.
    """
    frontend = github_auth_service.frontend_url()
    logger.info(
        "OAuth callback: path=%s flow_hint=%s has_code=%s has_state=%s error=%s",
        http_request.url.path,
        "telegram" if (state and github_auth_service.get_state_session_id(state) or "").startswith("telegram:") else "dashboard/unknown",
        bool(code), bool(state), bool(error),
    )

    # User cancelled or GitHub returned an authorization error
    if error:
        reason = "cancelled" if error == "access_denied" else "error"
        logger.info(f"GitHub OAuth returned error={error}")
        _log(http_request, "github", "oauth_failed", "failure",
             f"GitHub OAuth returned error={error}")
        if state and github_auth_service.is_telegram_session(
                github_auth_service.get_state_session_id(state)):
            return HTMLResponse(
                "<html><body style='font-family:sans-serif;text-align:center;padding:4rem'>"
                "<h2>GitHub authorization cancelled</h2>"
                "<p>Return to Telegram and resend your command to try again.</p>"
                "</body></html>",
                status_code=400,
            )
        return RedirectResponse(url=f"{frontend}/?github={reason}", status_code=302)

    if not code or not state:
        logger.info("OAuth callback outcome=missing_params -> dashboard redirect")
        return RedirectResponse(url=f"{frontend}/?github=error&reason=missing_params", status_code=302)

    session_id = _get_session_id(http_request) or ""
    state_session_id = github_auth_service.get_state_session_id(state) or ""
    is_telegram_flow = github_auth_service.is_telegram_session(state_session_id)

    success, info, _repo_url = github_auth_service.handle_callback(code, state, session_id)
    logger.info(
        "OAuth callback outcome=%s telegram_flow=%s state_session=%s",
        "success" if success else str(info), is_telegram_flow,
        "telegram:*" if is_telegram_flow else ("dashboard" if state_session_id else "none"),
    )

    if success:
        logger.info("GitHub OAuth completed successfully")
        _log(http_request, "github", "oauth_completed", "success",
             "GitHub account connected", actor=info if isinstance(info, str) else None)
        if is_telegram_flow:
            # Credential stays under telegram:{user_id}; show a Telegram-facing
            # success page instead of the dashboard.
            return HTMLResponse(
                "<html><body style='font-family:sans-serif;text-align:center;padding:4rem'>"
                "<h2>GitHub connected</h2>"
                "<p>Your GitHub account is now linked to TELEBOT.</p>"
                "<p>Return to Telegram and resend your command (e.g. <code>/modify ...</code>).</p>"
                "</body></html>",
                status_code=200,
            )
        # Rotate the session id now that it is bound to a verified GitHub
        # identity, then re-bind the credential to the new id.
        new_session_id = secrets.token_urlsafe(32)
        github_auth_service.rotate_session_credential(session_id, new_session_id)
        redirect = RedirectResponse(url=f"{frontend}/?github=connected", status_code=302)
        is_https = (
            http_request.url.scheme == "https"
            or http_request.headers.get("x-forwarded-proto") == "https"
        )
        redirect.set_cookie(
            key=github_auth_service.SESSION_COOKIE_NAME,
            value=new_session_id,
            max_age=60 * 60 * 24 * 30,
            httponly=True,
            samesite=_session_cookie_samesite(),
            secure=is_https,
            path="/",
        )
        return redirect

    reason_map = {
        "invalid_state": "invalid_state",
        "unknown_state": "unknown_state",
        "state_reused": "state_reused",
        "expired": "expired",
        "session_mismatch": "session_mismatch",
        "access_denied": "access_denied",
        "forbidden": "forbidden",
        "exchange_failed": "exchange_failed",
        "github_error": "github_error",
    }
    reason = reason_map.get(info, "error")
    logger.warning(f"GitHub OAuth failed: {info}")
    _log(http_request, "github", "oauth_failed", "failure",
         f"GitHub OAuth failed: {info}")
    if is_telegram_flow:
        detail = {
            "access_denied": "Your GitHub account cannot access this repository. The GitHub App may not be installed on it, or your account lacks permission.",
            "forbidden": "GitHub denied access to this repository (HTTP 403).",
            "expired": "The authorization link expired. Return to Telegram and try again.",
            "state_reused": "This authorization link was already used. Return to Telegram and request a new one.",
            "unknown_state": "This authorization link is invalid or was issued by a different server. Return to Telegram and try again.",
            "session_mismatch": "Session mismatch. Return to Telegram and try again.",
            "exchange_failed": "GitHub token exchange failed. Please try again.",
            "github_error": "Could not reach GitHub. Please try again.",
        }.get(reason, "Authorization failed. Please try again.")
        return HTMLResponse(
            "<html><body style='font-family:sans-serif;text-align:center;padding:4rem'>"
            "<h2>GitHub authorization failed</h2>"
            f"<p>{detail}</p>"
            "<p>Return to Telegram and resend your command to try again.</p>"
            "</body></html>",
            status_code=400,
        )
    logger.info("OAuth callback outcome=%s -> dashboard redirect (reason=%s)", info, reason)
    return RedirectResponse(url=f"{frontend}/?github=error&reason={reason}", status_code=302)


@app.get("/github/auth/status")
async def github_auth_status(http_request: Request):
    """Connection status for the current session (never exposes tokens)."""
    return github_auth_service.get_status_for_session(_get_session_id(http_request))


@app.get("/github/repo-access")
async def github_repo_access(repo_url: str, http_request: Request):
    """Verify authenticated user's read/write permissions on a repository,
    plus default branch and latest commit SHA. Never exposes tokens."""
    require_api_key(http_request)
    try:
        owner, repo = GitHubService.extract_owner_repo_from_url(repo_url)
        access = GitHubService.get_repo_access(owner, repo)
        return {"success": True, **access}
    except Exception as e:
        logger.warning(f"repo-access check failed for {repo_url}: {e}")
        return {"success": False, "error": str(e)[:200],
                "permissions": {"pull": False, "push": False, "admin": False}}

@app.post("/github/create-draft-pr")
async def github_create_draft_pr(request: dict, http_request: Request):
    """Create a draft PR with TELEBOT-verified changes. Requires push permission."""
    require_api_key(http_request)
    repo_url = request.get("repo_url") or request.get("repository_url")
    files = request.get("files") or {}
    changes = request.get("changes") or []
    title = request.get("title") or "TELEBOT AI modification"
    body = request.get("body") or ""
    if not repo_url or (not files and not changes):
        raise HTTPException(status_code=400, detail="repo_url and files or changes are required")
    try:
        owner, repo = GitHubService.extract_owner_repo_from_url(repo_url)
        if not files and changes:
            # reconstruct full file contents: fetch originals, apply old->new
            access = GitHubService.get_repo_access(owner, repo)
            branch = access.get("default_branch") or "main"
            by_file = {}
            for c in changes:
                by_file.setdefault(c.get("file"), []).append(c)
            for fpath, chs in by_file.items():
                try:
                    content = GitHubService.get_file_content(owner, repo, fpath, branch)
                except Exception:
                    continue
                for c in chs:
                    old_c, new_c = (c.get("old") or "").rstrip(), (c.get("new") or "").rstrip()
                    if old_c and old_c in content:
                        content = content.replace(old_c, new_c, 1)
                    elif new_c:
                        content += "\n" + new_c + "\n"
                files[fpath] = content
        result = GitHubService.create_draft_pr(owner, repo, None, files, title, body)
        _log(http_request, "git", "draft_pr_created", "success",
             f"Draft PR #{result['pr_number']} created", repository_url=repo_url)
        return {"success": True, **result}
    except PermissionError as e:
        raise HTTPException(status_code=403, detail=str(e))
    except Exception as e:
        logger.error(f"Draft PR failed: {e}")
        raise HTTPException(status_code=502, detail=f"Draft PR creation failed: {str(e)[:200]}")

@app.post("/github/auth/disconnect")
async def github_auth_disconnect(http_request: Request):
    """Disconnect GitHub: delete the stored credential for this session."""
    removed = github_auth_service.disconnect(_get_session_id(http_request))
    _log(http_request, "github", "disconnected" if removed else "disconnect_none",
         "success" if removed else "info",
         "GitHub account disconnected" if removed else "No GitHub connection to remove")
    return {"disconnected": removed}


# Bounded idempotency store for Telegram update_ids (duplicate webhook deliveries)
_processed_update_ids = OrderedDict()
_PROCESSED_UPDATE_LIMIT = 2000

# Commands that perform long-running work - acknowledge immediately
_SLOW_COMMANDS = {"/modify", "/commit", "/rollback", "/validate", "/risk"}


def _is_duplicate_update(update_id: Optional[int]) -> bool:
    if update_id is None:
        return False
    if update_id in _processed_update_ids:
        return True
    _processed_update_ids[update_id] = True
    while len(_processed_update_ids) > _PROCESSED_UPDATE_LIMIT:
        _processed_update_ids.popitem(last=False)
    return False


def process_telegram_command_background(user_id: int, username: Optional[str], chat_id: int, command: str, arguments: Optional[str], update_id: Optional[int] = None):
    """
    Background task to process Telegram command and send response.

    This runs after the webhook returns HTTP 200 to Telegram to avoid slow responses.
    """
    start_time = time.time()
    if _is_duplicate_update(update_id):
        logger.info(f"[BACKGROUND] Skipping duplicate update_id={update_id} for user {user_id}")
        return
    logger.info(f"[BACKGROUND] Processing command '{command}' for user {user_id} update_id={update_id} pid={os.getpid()}")

    # Instant acknowledgement for long-running commands so the user is not left waiting
    cmd_key = (command or "").split("@")[0].lower()
    if cmd_key in _SLOW_COMMANDS:
        ack_start = time.time()
        TelegramService.send_message(
            text="⏳ Request received. Processing your request...",
            chat_id=str(chat_id)
        )
        logger.info(f"[BACKGROUND] Ack sent for {cmd_key} in {(time.time() - ack_start) * 1000:.0f}ms")

    # Resolve this Telegram user's GitHub credential (if they completed OAuth)
    # and bind it for all GitHub API calls during this command - same mechanism
    # the dashboard uses via session cookie, keyed here as telegram:<user_id>.
    _gh_ctx = None
    try:
        _tg_token = github_auth_service.get_access_token_for_session(f"telegram:{user_id}")
        if _tg_token:
            _gh_ctx = _github_mod.set_request_access_token(_tg_token)
            logger.info(f"[BACKGROUND] Using GitHub credential for telegram user {user_id}")
    except Exception as _ghe:
        logger.warning(f"[BACKGROUND] GitHub credential lookup failed for telegram user {user_id}: {_ghe}")

    try:
        # Process the command through TelegramService
        process_start = time.time()
        response = TelegramService.process_command(
            user_id=user_id,
            username=username,
            command=command,
            arguments=arguments
        )
        process_duration = time.time() - process_start
        logger.info(f"[BACKGROUND] Command '{command}' processed in {process_duration * 1000:.0f}ms (success={response.get('success')})")
        if _gh_ctx is not None:
            _github_mod.reset_request_access_token(_gh_ctx)
            _gh_ctx = None

        logger.info(f"[BACKGROUND] Telegram command processed: {response['success']}")
        activity_service.log_event(
            category="telegram",
            event_type="command_completed" if response.get("success") else "command_failed",
            status="success" if response.get("success") else "failure",
            description=f"Telegram command '{command}' finished",
            actor=f"telegram:{user_id}",
            duration_ms=int(process_duration * 1000),
        )
        logger.info(f"[BACKGROUND] Response has reply_markup: {response.get('reply_markup') is not None}")

        # Send the message to Telegram (both success and error responses)
        if response.get("message"):
            send_start = time.time()
            TelegramService.send_message(
                text=response["message"],
                chat_id=str(chat_id),
                reply_markup=response.get("reply_markup")
            )
            send_duration = time.time() - send_start
            logger.info(f"[BACKGROUND] Telegram API call took {send_duration:.3f}s")
            logger.info("[BACKGROUND] Message sent to Telegram successfully")

        total_duration = time.time() - start_time
        logger.info(f"[BACKGROUND] Total background processing took {total_duration:.3f}s")

    except Exception as e:
        if '_gh_ctx' in dir() and _gh_ctx is not None:
            try:
                _github_mod.reset_request_access_token(_gh_ctx)
            except Exception:
                pass
        logger.error(f"[BACKGROUND] Error processing command '{command}' for user {user_id}: {str(e)}")
        try:
            TelegramService.send_message(
                text="❌ Sorry, something went wrong while processing your request. Please try again.",
                chat_id=str(chat_id)
            )
        except Exception:
            pass


@app.post("/telegram/webhook")
async def telegram_webhook(update: TelegramUpdate, background_tasks: BackgroundTasks, request: Request):
    """
    Handle Telegram bot webhook (real Telegram Update format)

    Accepts Telegram's Update JSON structure including message.chat.id, message.text, and message.from.username.
    Returns HTTP 200 immediately and processes commands in background to avoid slow responses.
    Protects endpoint with X-Telegram-Bot-Api-Secret-Token if secret token is configured.
    """
    webhook_start = time.time()

    # Verify secret token if configured in environment
    secret_token = os.getenv("TELEGRAM_SECRET_TOKEN") or os.getenv("TELEGRAM_WEBHOOK_SECRET")
    if secret_token:
        header_secret = request.headers.get("X-Telegram-Bot-Api-Secret-Token")
        if not header_secret or not hmac.compare_digest(header_secret, secret_token):
            logger.warning("Unauthorized webhook request: secret token mismatch")
            raise HTTPException(status_code=403, detail="Invalid Telegram secret token")

    if not update.message or not update.message.text:
        logger.info("Received webhook without message text, ignoring")
        webhook_duration = time.time() - webhook_start
        logger.info(f"Webhook response time (no text): {webhook_duration:.3f}s")
        return {"ok": True}

    message = update.message
    user_id = message.from_user.id if message.from_user else message.chat.id
    username = message.from_user.username if message.from_user else None
    chat_id = message.chat.id
    text = message.text

    logger.info(f"Received Telegram webhook route=/telegram/webhook user={user_id} chat={chat_id} pid={os.getpid()} update_id={update.update_id}")
    logger.info(f"Username: {username}")
    logger.info(f"Message text: {text}")
    logger.info(f"Message text length: {len(text)}")

    # Extract command and arguments
    # Only split if it's a command (starts with /)
    command = text
    arguments = None
    if text.startswith("/") and " " in text:
        parts = text.split(" ", 1)
        command = parts[0]
        arguments = parts[1]

    logger.info(f"Extracted command: '{command}'")
    logger.info(f"Extracted arguments: '{arguments}'")

    _log(request, "telegram", "command_received", "info",
         f"Telegram command {command} from user {user_id}",
         actor=f"telegram:{user_id}")

    # Add background task to process command
    logger.info(f"Adding background task for command: {command}")
    background_tasks.add_task(
        process_telegram_command_background,
        user_id=user_id,
        username=username,
        chat_id=chat_id,
        command=command,
        arguments=arguments,
        update_id=update.update_id
    )

    webhook_duration = time.time() - webhook_start
    logger.info(f"Webhook response time (HTTP 200 returned): {webhook_duration:.3f}s")

    return {"ok": True}


@app.post("/telegram/webhook/legacy", response_model=TelegramCommandResponse)
async def telegram_webhook_legacy(request: TelegramCommandRequest, raw_request: Request):
    """
    Legacy webhook endpoint for custom TelegramCommandRequest format

    Kept for backward compatibility with manual testing.
    Protects endpoint with X-Telegram-Bot-Api-Secret-Token if secret token is configured.
    """
    secret_token = os.getenv("TELEGRAM_SECRET_TOKEN") or os.getenv("TELEGRAM_WEBHOOK_SECRET")
    if secret_token:
        header_secret = raw_request.headers.get("X-Telegram-Bot-Api-Secret-Token")
        if not header_secret or not hmac.compare_digest(header_secret, secret_token):
            logger.warning("Unauthorized legacy webhook request: secret token mismatch")
            raise HTTPException(status_code=403, detail="Invalid Telegram secret token")

    logger.info(f"Received legacy Telegram webhook from user {request.user_id}")
    logger.info(f"Command: {request.command}")
    logger.info(f"Arguments: {request.arguments}")

    # Special logging for /start command
    if request.command.lower() == "/start":
        logger.info("START command received - preparing to send welcome message with keyboard")

    try:
        # Process the command through TelegramService
        response = TelegramService.process_command(
            user_id=request.user_id,
            username=request.username,
            command=request.command,
            arguments=request.arguments
        )

        logger.info(f"Telegram command processed: {response['success']}")
        logger.info(f"Response message: {response.get('message', 'N/A')}")
        logger.info(f"Response has reply_markup: {response.get('reply_markup') is not None}")

        # Send response message to Telegram if message text is present
        try:
            if response.get("message"):
                if request.command.lower() == "/start":
                    logger.info("Sending welcome message with keyboard")
                    logger.info(f"Chat ID: {request.user_id}")
                    logger.info(f"Reply Markup: {response.get('reply_markup')}")

                TelegramService.send_message(
                    text=response["message"],
                    chat_id=str(request.user_id),
                    reply_markup=response.get("reply_markup")
                )
                logger.info("Message sent to Telegram successfully")
        except Exception as e:
            logger.error(f"Failed to send message to Telegram: {str(e)}")
            # Still return the response even if sending fails

        return response

    except ValueError as e:
        logger.error(f"Validation error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Internal server error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to process Telegram command: {str(e)}")


@app.get("/telegram/status", response_model=TelegramBotStatus)
async def get_telegram_status():
    """
    Get Telegram bot status

    Returns the current status of the Telegram bot including
    connected users, active sessions, and command statistics.
    """
    logger.info("Received Telegram status request")

    try:
        # Get bot status from TelegramService
        status = TelegramService.get_bot_status()

        response = TelegramBotStatus(
            success=True,
            bot_status=status["bot_status"],
            connected_users=status["connected_users"],
            active_sessions=status["active_sessions"],
            total_commands=status["total_commands"]
        )

        logger.info(f"Telegram status retrieved: {status['bot_status']}")
        return response

    except Exception as e:
        logger.error(f"Internal server error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to retrieve Telegram status: {str(e)}")


@app.get("/telegram/test")
async def test_telegram():
    """
    Test Telegram bot by sending a test message

    Sends a test message to Telegram using the configured bot token and chat ID.
    """
    logger.info("Received Telegram test request")

    try:
        # Send test message
        test_message = "TeleBot is working successfully 🚀"
        result = TelegramService.send_message(test_message)

        return {
            "success": True,
            "message": "Test message sent successfully",
            "telegram_response": result
        }

    except ValueError as e:
        logger.error(f"Configuration error: {str(e)}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error(f"Internal server error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to send test message: {str(e)}")



