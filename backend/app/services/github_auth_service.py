"""
GitHub App user-authorization service.

Implements the GitHub App "user authorization" (user-to-server) OAuth flow:
  1. Backend generates a single-use state + PKCE verifier and returns the
     official github.com authorize URL.
  2. User approves on GitHub; GitHub redirects to our callback with ?code&state.
  3. Backend validates state (exists, unexpired, unused, session-bound),
     exchanges the code server-side for a user access token, verifies the
     token can actually read the requested repository, then stores the token
     Fernet-encrypted in the database bound to the TELEBOT session cookie.

Tokens are NEVER returned to the frontend and NEVER logged.
"""

import os
import re
import json
import base64
import hashlib
import secrets
import logging
from datetime import datetime, timedelta
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet, InvalidToken

from app.db import database as _db
from app.db.models import GitHubCredential, GitHubOAuthState

logger = logging.getLogger(__name__)

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"


def _ensure_expires_at_column() -> None:
    """Additive migration: github_credentials.expires_at for token expiry."""
    try:
        db = _db.SessionLocal()
        try:
            db.execute(__import__("sqlalchemy").text(
                "ALTER TABLE github_credentials ADD COLUMN expires_at DATETIME"))
            db.commit()
        except Exception:
            db.rollback()  # column already exists
        finally:
            db.close()
    except Exception as exc:
        logger.warning(f"expires_at migration check failed: {exc}")


_ensure_expires_at_column()
TOKEN_URL = "https://github.com/login/oauth/access_token"
API_BASE = "https://api.github.com"

STATE_TTL_MINUTES = 10
SESSION_COOKIE_NAME = "telebot_session"


def _env(name: str) -> str:
    return (os.getenv(name) or "").strip()


def is_configured() -> bool:
    """True when the GitHub App credentials and an encryption key are set."""
    return bool(
        _env("GITHUB_APP_CLIENT_ID")
        and _env("GITHUB_APP_CLIENT_SECRET")
        and _fernet() is not None
    )


def _fernet() -> Fernet | None:
    """Build a Fernet cipher from GITHUB_TOKEN_ENCRYPTION_KEY (urlsafe-b64 32 bytes)."""
    key = _env("GITHUB_TOKEN_ENCRYPTION_KEY")
    if not key:
        return None
    try:
        return Fernet(key.encode())
    except Exception:
        logger.error("GITHUB_TOKEN_ENCRYPTION_KEY is not a valid Fernet key")
        return None


def _callback_url() -> str:
    """OAuth redirect_uri - must match the GitHub App callback URL exactly."""
    explicit = _env("GITHUB_APP_CALLBACK_URL")
    if explicit:
        return explicit
    base = _env("BACKEND_PUBLIC_URL") or "http://localhost:8000"
    return f"{base.rstrip('/')}/github/auth/callback"


def frontend_url() -> str:
    return (_env("FRONTEND_URL") or "http://localhost:5173").rstrip("/")


def _encrypt(plaintext: str) -> str:
    f = _fernet()
    if f is None:
        raise RuntimeError("GitHub credential encryption is not configured")
    return f.encrypt(plaintext.encode()).decode()


def _decrypt(ciphertext: str) -> str:
    f = _fernet()
    if f is None:
        raise RuntimeError("GitHub credential encryption is not configured")
    try:
        return f.decrypt(ciphertext.encode()).decode()
    except InvalidToken:
        logger.error("Failed to decrypt stored GitHub credential (key changed?)")
        raise


def _pkce_pair() -> tuple[str, str]:
    """Return (code_verifier, code_challenge) using S256."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    return verifier, challenge


def create_authorization(session_id: str, repo_url: str) -> str:
    """
    Persist an OAuth state row and return the GitHub authorize URL.

    Raises ValueError if GitHub App auth is not configured.
    """
    if not is_configured():
        raise ValueError("GitHub App authentication is not configured on the server")

    state = secrets.token_urlsafe(32)
    verifier, challenge = _pkce_pair()
    expires = datetime.utcnow() + timedelta(minutes=STATE_TTL_MINUTES)

    db = _db.SessionLocal()
    try:
        # Opportunistic cleanup of expired states
        db.query(GitHubOAuthState).filter(GitHubOAuthState.expires_at < datetime.utcnow()).delete()
        db.add(GitHubOAuthState(
            state=state,
            session_id=session_id,
            repo_url=repo_url,
            code_verifier=verifier,
            expires_at=expires,
            used=False,
        ))
        db.commit()
    finally:
        db.close()

    params = {
        "client_id": _env("GITHUB_APP_CLIENT_ID"),
        "redirect_uri": _callback_url(),
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    url = f"{AUTHORIZE_URL}?{urlencode(params)}"
    logger.info(f"Created GitHub OAuth state for session {session_id[:8]}... repo={repo_url}")
    return url


def _exchange_code(code: str, code_verifier: str | None) -> dict:
    """Exchange an authorization code for a user access token (server-side)."""
    payload = {
        "client_id": _env("GITHUB_APP_CLIENT_ID"),
        "client_secret": _env("GITHUB_APP_CLIENT_SECRET"),
        "code": code,
        "redirect_uri": _callback_url(),
    }
    if code_verifier:
        payload["code_verifier"] = code_verifier

    resp = requests.post(
        TOKEN_URL,
        data=payload,
        headers={"Accept": "application/json"},
        timeout=(5, 15),
    )
    resp.raise_for_status()
    data = resp.json()
    if "error" in data:
        raise ValueError(f"GitHub token exchange failed: {data.get('error_description') or data['error']}")
    if not data.get("access_token"):
        raise ValueError("GitHub token exchange returned no access token")
    return data


def _fetch_github_user(access_token: str) -> dict:
    resp = requests.get(
        f"{API_BASE}/user",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {access_token}",
        },
        timeout=(5, 10),
    )
    resp.raise_for_status()
    return resp.json()


def _verify_repo_access(access_token: str, repo_url: str) -> int:
    """
    Check the user token can read the requested repository.

    Returns the HTTP status code from GitHub (200 = access granted).
    404 means the repo is private AND (the GitHub App is not installed on
    it OR the user lacks access) - GitHub deliberately returns 404 for
    both cases to avoid leaking existence.
    """
    from app.services.github import GitHubService

    try:
        owner, repo = GitHubService.extract_owner_repo_from_url(repo_url)
    except ValueError:
        return 0

    # Let requests.RequestException propagate so handle_callback maps it
    # to "github_error" rather than misreporting a network failure.
    resp = requests.get(
        f"{API_BASE}/repos/{owner}/{repo}",
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {access_token}",
        },
        timeout=(5, 10),
    )
    return resp.status_code


def handle_callback(code: str, state: str, session_id: str) -> tuple[bool, str, str | None]:
    """
    Validate state, exchange code, verify repo access, store credential.

    Returns (success, github_login_or_message, repo_url_or_None).
    """
    db = _db.SessionLocal()
    try:
        row = db.query(GitHubOAuthState).filter(GitHubOAuthState.state == state).first()

        if row is None:
            logger.warning("GitHub OAuth callback with unknown state (prefix=%s)", (state or "")[:8])
            return False, "unknown_state", None

        # Single-use: mark consumed immediately to prevent replay
        if row.used:
            logger.warning("GitHub OAuth callback with already-used state (prefix=%s)", state[:8])
            return False, "state_reused", None
        row.used = True

        # Expiry check
        if row.expires_at < datetime.utcnow():
            db.commit()
            logger.warning("GitHub OAuth callback with expired state")
            return False, "expired", None

        # Session binding: dashboard flows require the session cookie to match
        # the one that initiated OAuth (CSRF protection). Telegram flows have no
        # browser cookie - the single-use, expiring state token is the bearer
        # secret and already binds the credential to telegram:{user_id}.
        if not row.session_id.startswith("telegram:") and row.session_id != session_id:
            db.commit()
            logger.warning("GitHub OAuth callback session mismatch")
            return False, "session_mismatch", None

        repo_url = row.repo_url
        verifier = row.code_verifier
        bound_session_id = row.session_id
        db.commit()
    finally:
        db.close()

    try:
        token_data = _exchange_code(code, verifier)
        access_token = token_data["access_token"]

        user = _fetch_github_user(access_token)
        login = user.get("login", "unknown")
        github_user_id = user.get("id")

        # Verify the authenticated account can actually access the repo.
        # GitHub returns 404 both when the app is not installed on the repo
        # and when the user lacks access - the message must cover both.
        repo_status = _verify_repo_access(access_token, repo_url)
        if repo_status != 200:
            logger.warning(
                f"GitHub user {login} repo check for {repo_url} returned HTTP {repo_status} "
                f"(app likely not installed on the repository)"
            )
            reason = "forbidden" if repo_status == 403 else "access_denied"
            return False, reason, None

        _store_credential(bound_session_id, github_user_id, login, access_token, token_data)
        logger.info(f"GitHub credential stored for session {session_id[:8]}... login={login}")
        return True, login, repo_url

    except requests.RequestException as e:
        logger.error(f"GitHub API error during OAuth callback: {e}")
        return False, "github_error", None
    except ValueError as e:
        logger.error(f"GitHub OAuth error: {e}")
        return False, "exchange_failed", None
    except Exception as e:
        logger.error(f"Unexpected error during GitHub OAuth callback: {e}")
        return False, "error", None


def _token_expiry(token_data: dict):
    """Compute credential expiry from GitHub's expires_in (seconds), if present."""
    expires_in = token_data.get("expires_in")
    if expires_in:
        try:
            return datetime.utcnow() + timedelta(seconds=int(expires_in))
        except (TypeError, ValueError):
            pass
    return None


def _credential_expired(cred) -> bool:
    if cred.expires_at:
        return cred.expires_at < datetime.utcnow()
    # Legacy rows have no expires_at. GitHub App user tokens live ~8h;
    # treat credentials older than that as expired so dead tokens are
    # never bound to requests (they only produce GitHub 401s anyway).
    if cred.created_at:
        return cred.created_at < datetime.utcnow() - timedelta(hours=8)
    return False


def _store_credential(session_id: str, github_user_id: int, login: str,
                      access_token: str, token_data: dict) -> None:
    db = _db.SessionLocal()
    try:
        existing = db.query(GitHubCredential).filter(
            GitHubCredential.session_id == session_id
        ).first()
        enc = _encrypt(access_token)
        if existing:
            existing.github_user_id = github_user_id
            existing.github_login = login
            existing.access_token_encrypted = enc
            existing.token_type = token_data.get("token_type")
            existing.scope = token_data.get("scope")
            existing.revoked = False
            existing.expires_at = _token_expiry(token_data)
            existing.updated_at = datetime.utcnow()
        else:
            db.add(GitHubCredential(
                session_id=session_id,
                github_user_id=github_user_id,
                github_login=login,
                access_token_encrypted=enc,
                token_type=token_data.get("token_type"),
                scope=token_data.get("scope"),
                expires_at=_token_expiry(token_data),
            ))
        db.commit()
    finally:
        db.close()


def get_state_session_id(state: str) -> str | None:
    """Return the session_id bound to an OAuth state row (never raises)."""
    db = _db.SessionLocal()
    try:
        row = db.query(GitHubOAuthState).filter(GitHubOAuthState.state == state).first()
        return row.session_id if row else None
    except Exception:
        return None
    finally:
        db.close()


def is_telegram_session(session_id: str | None) -> bool:
    return bool(session_id) and session_id.startswith("telegram:")


def rotate_session_credential(old_session_id: str, new_session_id: str) -> None:
    """
    Re-bind a stored credential to a fresh session id after successful
    authentication (session-id rotation / fixation hardening).
    """
    db = _db.SessionLocal()
    try:
        cred = db.query(GitHubCredential).filter(
            GitHubCredential.session_id == old_session_id
        ).first()
        if cred is not None:
            cred.session_id = new_session_id
            db.commit()
    finally:
        db.close()


def get_credential_for_session(session_id: str) -> GitHubCredential | None:
    """Return the active (non-revoked) credential row for a session, if any."""
    if not session_id:
        return None
    db = _db.SessionLocal()
    try:
        cred = db.query(GitHubCredential).filter(
            GitHubCredential.session_id == session_id,
            GitHubCredential.revoked == False,  # noqa: E712
        ).first()
        # Treat expired credentials as absent so callers fall back safely
        # (anonymous public reads / re-authorization) instead of sending a
        # dead token that GitHub rejects with 401.
        if cred is not None and _credential_expired(cred):
            return None
        return cred
    finally:
        db.close()


def get_access_token_for_session(session_id: str) -> str | None:
    """
    Return the decrypted GitHub user access token for a session.

    Returns None when no credential exists or decryption fails
    (e.g. revoked/expired credentials are treated as absent).
    """
    cred = get_credential_for_session(session_id)
    if cred is None:
        return None
    try:
        token = _decrypt(cred.access_token_encrypted)
    except Exception:
        return None

    db = _db.SessionLocal()
    try:
        row = db.query(GitHubCredential).filter(GitHubCredential.id == cred.id).first()
        if row:
            row.last_used_at = datetime.utcnow()
            db.commit()
    finally:
        db.close()
    return token


def get_status_for_session(session_id: str) -> dict:
    """Public-safe status - never includes token material."""
    cred = get_credential_for_session(session_id)
    if cred is None:
        return {"connected": False, "github_login": None}
    return {"connected": True, "github_login": cred.github_login}


def disconnect(session_id: str) -> bool:
    """Revoke and delete the stored credential for a session."""
    db = _db.SessionLocal()
    try:
        cred = db.query(GitHubCredential).filter(
            GitHubCredential.session_id == session_id
        ).first()
        if cred is None:
            return False
        db.delete(cred)
        db.commit()
        logger.info(f"GitHub credential removed for session {session_id[:8]}...")
        return True
    finally:
        db.close()
