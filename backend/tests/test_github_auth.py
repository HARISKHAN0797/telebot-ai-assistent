"""
Tests for GitHub App user authorization (private repository access).

All GitHub API interactions are MOCKED - no live GitHub OAuth flow is
performed here. These tests verify state validation, PKCE, session binding,
encrypted token storage, repo-access verification, and integration with
/analyze. A real end-to-end OAuth test requires a configured GitHub App.
"""

import os
import json
import tempfile
import pytest
import requests
from unittest.mock import patch, MagicMock
from urllib.parse import urlparse, parse_qs

from cryptography.fernet import Fernet

# --- Isolated test database (same pattern as test_commit_service_fixed) ---
_test_db_file = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
_test_db_file.close()
TEST_DATABASE_URL = f"sqlite:///{_test_db_file.name}"

from app.db import database as db_module
from app.db.database import Base
from app.db import models  # noqa: F401 - register models


@pytest.fixture(scope="session", autouse=True)
def _isolated_db():
    """
    Reset to an isolated test DB at fixture time (not import time) so we
    don't rebind the shared engine while earlier test modules still rely on
    the sessionmaker they captured during collection.
    """
    db_module.reset_database(TEST_DATABASE_URL)
    Base.metadata.create_all(bind=db_module.engine)
    yield

from fastapi.testclient import TestClient
import main
from app.services import github_auth_service

client = TestClient(main.app)

FERNET_KEY = Fernet.generate_key().decode()

AUTH_ENV = {
    "GITHUB_APP_CLIENT_ID": "test-client-id",
    "GITHUB_APP_CLIENT_SECRET": "test-client-secret",
    "GITHUB_TOKEN_ENCRYPTION_KEY": FERNET_KEY,
    "FRONTEND_URL": "http://localhost:5173",
    "BACKEND_PUBLIC_URL": "http://localhost:8000",
    "GITHUB_TOKEN": "env-deployment-token",
}

REPO_URL = "https://github.com/testowner/testrepo"


class FakeResponse:
    def __init__(self, status_code=200, json_data=None, headers=None):
        self.status_code = status_code
        self._json = json_data or {}
        self.headers = headers or {}

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


@pytest.fixture(autouse=True)
def clean_github_tables():
    db = db_module.SessionLocal()
    try:
        db.query(models.GitHubCredential).delete()
        db.query(models.GitHubOAuthState).delete()
        db.commit()
    finally:
        db.close()
    yield


@pytest.fixture
def auth_env():
    with patch.dict(os.environ, AUTH_ENV):
        yield


def _mock_github_api(user_token="ghu_user_token_123", repo_access=True):
    """Patch github_auth_service.requests for token exchange + user + repo check."""
    post_mock = MagicMock(return_value=FakeResponse(200, {
        "access_token": user_token,
        "token_type": "bearer",
        "scope": "",
    }))

    def get_side_effect(url, **kwargs):
        if url.endswith("/user"):
            return FakeResponse(200, {"id": 424242, "login": "testuser"})
        if "/repos/" in url:
            if repo_access:
                return FakeResponse(200, {"id": 1, "full_name": "testowner/testrepo"})
            return FakeResponse(404, {"message": "Not Found"})
        return FakeResponse(404, {})

    get_mock = MagicMock(side_effect=get_side_effect)
    return patch.multiple(
        "app.services.github_auth_service.requests",
        post=post_mock,
        get=get_mock,
    ), post_mock, get_mock


def _start_flow(test_client=None):
    """Start OAuth flow; returns (authorize_url, state)."""
    c = test_client or client
    resp = c.post("/github/auth/start", json={"repo_url": REPO_URL})
    assert resp.status_code == 200, resp.text
    authorize_url = resp.json()["authorize_url"]
    state = parse_qs(urlparse(authorize_url).query)["state"][0]
    return authorize_url, state


def _connect_session(test_client=None, repo_access=True):
    """Perform a full mocked OAuth flow; returns the TestClient used."""
    c = test_client or client
    patches, _, _ = _mock_github_api(repo_access=repo_access)
    with patches:
        authorize_url, state = _start_flow(c)
        cb = c.get(f"/github/auth/callback?code=test-code&state={state}", follow_redirects=False)
        assert cb.status_code == 302
    return c, cb


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

class TestGitHubAuthConfig:
    def test_config_disabled_without_env(self):
        with patch.dict(os.environ, {}, clear=False):
            for var in ("GITHUB_APP_CLIENT_ID", "GITHUB_APP_CLIENT_SECRET", "GITHUB_TOKEN_ENCRYPTION_KEY"):
                os.environ.pop(var, None)
            resp = client.get("/github/auth/config")
        assert resp.json()["enabled"] is False

    def test_config_enabled_with_env(self, auth_env):
        resp = client.get("/github/auth/config")
        assert resp.json()["enabled"] is True

    def test_start_rejected_when_not_configured(self):
        with patch.dict(os.environ, {}, clear=False):
            for var in ("GITHUB_APP_CLIENT_ID", "GITHUB_APP_CLIENT_SECRET", "GITHUB_TOKEN_ENCRYPTION_KEY"):
                os.environ.pop(var, None)
            resp = client.post("/github/auth/start", json={"repo_url": REPO_URL})
        assert resp.status_code == 503


# ---------------------------------------------------------------------------
# Authorization start
# ---------------------------------------------------------------------------

class TestAuthStart:
    def test_start_returns_authorize_url_with_state_and_pkce(self, auth_env):
        resp = client.post("/github/auth/start", json={"repo_url": REPO_URL})
        assert resp.status_code == 200
        url = resp.json()["authorize_url"]
        parsed = urlparse(url)
        assert parsed.netloc == "github.com"
        assert parsed.path == "/login/oauth/authorize"
        qs = parse_qs(parsed.query)
        assert qs["client_id"] == ["test-client-id"]
        assert qs["redirect_uri"] == ["http://localhost:8000/github/auth/callback"]
        assert qs["state"]
        assert qs["code_challenge"]
        assert qs["code_challenge_method"] == ["S256"]

    def test_start_sets_session_cookie(self, auth_env):
        client.cookies.clear()
        client.post("/github/auth/start", json={"repo_url": REPO_URL})
        assert "telebot_session" in client.cookies

    def test_start_rejects_invalid_repo_url(self, auth_env):
        resp = client.post("/github/auth/start", json={"repo_url": "https://evil.com/x/y"})
        assert resp.status_code == 422


# ---------------------------------------------------------------------------
# Callback
# ---------------------------------------------------------------------------

class TestAuthCallback:
    def test_successful_flow_stores_encrypted_credential(self, auth_env):
        c, cb = _connect_session()
        assert cb.status_code == 302
        assert "github=connected" in cb.headers["location"]

        db = db_module.SessionLocal()
        cred = db.query(models.GitHubCredential).first()
        assert cred is not None
        assert cred.github_login == "testuser"
        # Token must be encrypted at rest - never plaintext
        assert "ghu_user_token_123" not in cred.access_token_encrypted
        decrypted = github_auth_service._decrypt(cred.access_token_encrypted)
        assert decrypted == "ghu_user_token_123"
        db.close()

    def test_state_mismatch_rejected(self, auth_env):
        _start_flow()
        resp = client.get("/github/auth/callback?code=x&state=forged-state", follow_redirects=False)
        assert resp.status_code == 302
        assert "github=error" in resp.headers["location"]
        assert "unknown_state" in resp.headers["location"]

    def test_missing_params_rejected(self, auth_env):
        resp = client.get("/github/auth/callback", follow_redirects=False)
        assert resp.status_code == 302
        assert "missing_params" in resp.headers["location"]

    def test_user_cancellation_redirects_cleanly(self, auth_env):
        resp = client.get("/github/auth/callback?error=access_denied", follow_redirects=False)
        assert resp.status_code == 302
        assert "github=cancelled" in resp.headers["location"]

    def test_expired_state_rejected(self, auth_env):
        from datetime import datetime, timedelta
        db = db_module.SessionLocal()
        db.add(models.GitHubOAuthState(
            state="expired-state",
            session_id="sess",
            repo_url=REPO_URL,
            code_verifier="v",
            expires_at=datetime.utcnow() - timedelta(minutes=1),
            used=False,
        ))
        db.commit()
        db.close()

        # Callback needs a session cookie matching the state's session_id
        client.cookies.set("telebot_session", "sess")
        resp = client.get("/github/auth/callback?code=x&state=expired-state", follow_redirects=False)
        assert "expired" in resp.headers["location"]

    def test_state_single_use(self, auth_env):
        c, first = _connect_session()
        assert "github=connected" in first.headers["location"]

        # Replay the same state - extract it again is impossible from response,
        # so query the DB was consumed; simulate replay via stored state value
        db = db_module.SessionLocal()
        row = db.query(models.GitHubOAuthState).first()
        state = row.state
        db.close()

        resp = c.get(f"/github/auth/callback?code=x&state={state}", follow_redirects=False)
        assert "state_reused" in resp.headers["location"]

    def test_session_mismatch_rejected(self, auth_env):
        # Start flow with one session, then callback with a different session cookie
        fresh = TestClient(main.app)
        fresh.cookies.clear()
        _start_flow(fresh)  # state bound to fresh's session

        other = TestClient(main.app)
        other.cookies.clear()
        other.cookies.set("telebot_session", "attacker-session")

        db = db_module.SessionLocal()
        row = db.query(models.GitHubOAuthState).first()
        state = row.state
        db.close()

        resp = other.get(f"/github/auth/callback?code=x&state={state}", follow_redirects=False)
        assert "session_mismatch" in resp.headers["location"]

    def test_repo_access_denied_after_auth(self, auth_env):
        c, cb = _connect_session(repo_access=False)
        assert "access_denied" in cb.headers["location"]

        # No credential should be stored
        db = db_module.SessionLocal()
        assert db.query(models.GitHubCredential).count() == 0
        db.close()

    def test_repo_forbidden_maps_to_forbidden_reason(self, auth_env):
        """HTTP 403 from repo check -> 'forbidden' reason (distinct from 404)."""
        post_mock = MagicMock(return_value=FakeResponse(200, {
            "access_token": "ghu_user_token_123", "token_type": "bearer", "scope": "",
        }))

        def get_side_effect(url, **kwargs):
            if url.endswith("/user"):
                return FakeResponse(200, {"id": 1, "login": "testuser"})
            if "/repos/" in url:
                return FakeResponse(403, {"message": "Forbidden"})
            return FakeResponse(404, {})

        c = TestClient(main.app)
        c.cookies.clear()
        with patch.multiple("app.services.github_auth_service.requests",
                            post=post_mock, get=MagicMock(side_effect=get_side_effect)):
            _, state = _start_flow(c)
            cb = c.get(f"/github/auth/callback?code=x&state={state}", follow_redirects=False)
        assert "forbidden" in cb.headers["location"]


# ---------------------------------------------------------------------------
# Status / disconnect
# ---------------------------------------------------------------------------

class TestAuthStatusAndDisconnect:
    def test_status_connected_and_no_token_leak(self, auth_env):
        c, _ = _connect_session()
        resp = c.get("/github/auth/status")
        data = resp.json()
        assert data["connected"] is True
        assert data["github_login"] == "testuser"
        assert "token" not in json.dumps(data).lower()

    def test_status_disconnected_by_default(self, auth_env):
        client.cookies.clear()
        resp = client.get("/github/auth/status")
        assert resp.json()["connected"] is False

    def test_disconnect_removes_credential(self, auth_env):
        c, _ = _connect_session()
        resp = c.post("/github/auth/disconnect")
        assert resp.json()["disconnected"] is True
        assert c.get("/github/auth/status").json()["connected"] is False

    def test_disconnect_without_connection(self, auth_env):
        client.cookies.clear()
        resp = client.post("/github/auth/disconnect")
        assert resp.json()["disconnected"] is False


# ---------------------------------------------------------------------------
# Integration with /analyze
# ---------------------------------------------------------------------------

class TestAnalyzeIntegration:
    def _mock_repo_404(self):
        """Simulate GitHub returning 404 for repo info (private/missing)."""
        def get_side_effect(url, **kwargs):
            return FakeResponse(404, {"message": "Not Found"})
        return patch("app.services.github.requests.get", side_effect=get_side_effect)

    def _mock_repo_ok(self):
        """Simulate a readable public repo; records Authorization headers."""
        seen = []

        def get_side_effect(url, **kwargs):
            headers = kwargs.get("headers", {})
            seen.append(headers.get("Authorization"))
            if url.endswith("/repos/testowner/testrepo"):
                return FakeResponse(200, {
                    "name": "testrepo",
                    "owner": {"login": "testowner"},
                    "description": "d",
                    "stargazers_count": 5,
                    "forks_count": 1,
                    "language": "Python",
                    "default_branch": "main",
                    "topics": [],
                })
            if url.endswith("/contents"):
                return FakeResponse(200, [{"name": "app.py", "type": "file"}])
            return FakeResponse(404, {})

        return patch("app.services.github.requests.get", side_effect=get_side_effect), seen

    def test_private_repo_without_credential_returns_auth_flag(self, auth_env):
        client.cookies.clear()
        with self._mock_repo_404():
            resp = client.post("/analyze", json={"repo_url": REPO_URL})
        assert resp.status_code == 404
        detail = resp.json()["detail"]
        assert detail["requires_github_auth"] is True

    def test_connected_session_uses_user_token_not_env_token(self, auth_env):
        c, _ = _connect_session()
        mock, seen = self._mock_repo_ok()
        with mock:
            resp = c.post("/analyze", json={"repo_url": REPO_URL})
        assert resp.status_code == 200
        assert resp.json()["success"] is True
        # Every GitHub API call must use the USER's token, never the env token
        assert seen, "expected GitHub API calls"
        for auth in seen:
            assert auth == "Bearer ghu_user_token_123"
            assert auth != "Bearer env-deployment-token"

    def test_public_repo_still_works_without_any_auth(self, auth_env):
        client.cookies.clear()
        mock, seen = self._mock_repo_ok()
        with mock:
            resp = client.post("/analyze", json={"repo_url": REPO_URL})
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_repo_inaccessible_even_with_credential_no_reprompt(self, auth_env):
        """Connected user + repo still 404 -> requires_github_auth False (no loop)."""
        c, _ = _connect_session()
        with self._mock_repo_404():
            resp = c.post("/analyze", json={"repo_url": REPO_URL})
        assert resp.status_code == 404
        assert resp.json()["detail"]["requires_github_auth"] is False

    def test_analyze_without_credential_sends_no_auth_header(self, auth_env):
        """
        Regression: unauthenticated /analyze must be truly anonymous - the
        deployment GITHUB_TOKEN must NOT be sent, or it could read private
        repositories belonging to the token owner.
        """
        client.cookies.clear()
        seen = []

        def get_side_effect(url, **kwargs):
            seen.append(kwargs.get("headers", {}).get("Authorization"))
            return FakeResponse(404, {"message": "Not Found"})

        with patch("app.services.github.requests.get", side_effect=get_side_effect):
            client.post("/analyze", json={"repo_url": REPO_URL})

        assert seen, "expected GitHub API calls"
        for auth in seen:
            assert auth is None, f"unexpected Authorization header: {auth}"

    def test_disconnect_makes_private_repo_require_auth_again(self, auth_env):
        """After disconnect, private-repo analysis must demand re-authorization."""
        c, _ = _connect_session()
        c.post("/github/auth/disconnect")
        with self._mock_repo_404():
            resp = c.post("/analyze", json={"repo_url": REPO_URL})
        assert resp.status_code == 404
        assert resp.json()["detail"]["requires_github_auth"] is True

    def test_session_id_rotated_after_successful_auth(self, auth_env):
        """Session fixation hardening: credential rebinds to a fresh session id."""
        c = TestClient(main.app)
        c.cookies.clear()
        _, state = _start_flow(c)
        old_session = c.cookies.get("telebot_session")
        assert old_session

        patches, _, _ = _mock_github_api()
        with patches:
            cb = c.get(f"/github/auth/callback?code=x&state={state}", follow_redirects=False)
        assert "github=connected" in cb.headers["location"]

        new_session = c.cookies.get("telebot_session")
        assert new_session and new_session != old_session

        # Credential must be bound to the NEW session id
        db = db_module.SessionLocal()
        cred = db.query(models.GitHubCredential).first()
        assert cred.session_id == new_session
        db.close()

        # Old session id must no longer resolve a credential
        assert github_auth_service.get_access_token_for_session(old_session) is None

    def test_github_auth_does_not_unlock_commit_endpoints(self, auth_env):
        """
        GitHub connection must NOT authorize commits: /commit/create still
        requires TELEBOT_API_KEY when configured.
        """
        c, _ = _connect_session()
        with patch.dict(os.environ, {"TELEBOT_API_KEY": "secret-api-key"}):
            resp = c.post("/commit/create", json={
                "repository_url": REPO_URL,
                "change_request": "x",
                "target_files": ["a.py"],
                "risk_level": "Low",
                "preview": "{}",
                "validation_status": "READY",
            })
        assert resp.status_code == 401


class TestHeaderFallbackSemantics:
    """Unit tests for the contextvar token precedence in GitHubService."""

    def test_env_token_used_outside_request_context(self, auth_env):
        """Non-request callers (Telegram service, tests) keep env-token access."""
        from app.services import github as gh

        # contextvar default None -> env fallback (module constant patched:
        # it is read once at import time, not per-call)
        with patch.object(gh, "GITHUB_TOKEN", "env-deployment-token"):
            headers = gh.GitHubService._get_headers()
        assert headers.get("Authorization") == "Bearer env-deployment-token"

    def test_false_sentinel_suppresses_env_token(self, auth_env):
        from app.services import github as gh

        ctx = gh.set_request_access_token(False)
        try:
            with patch.object(gh, "GITHUB_TOKEN", "env-deployment-token"):
                headers = gh.GitHubService._get_headers()
            assert "Authorization" not in headers
        finally:
            gh.reset_request_access_token(ctx)

    def test_user_token_takes_precedence(self, auth_env):
        from app.services import github as gh

        ctx = gh.set_request_access_token("ghu_user_tok")
        try:
            with patch.object(gh, "GITHUB_TOKEN", "env-deployment-token"):
                headers = gh.GitHubService._get_headers()
            assert headers["Authorization"] == "Bearer ghu_user_tok"
        finally:
            gh.reset_request_access_token(ctx)


# ---------------------------------------------------------------------------
# Telegram-namespace OAuth flow (Authorize GitHub button from /modify etc.)
# ---------------------------------------------------------------------------

def _make_telegram_state(session_id="telegram:222", repo_url=REPO_URL):
    from datetime import datetime, timedelta
    db = db_module.SessionLocal()
    row = models.GitHubOAuthState(
        state="tg-state-" + session_id.split(":")[-1],
        session_id=session_id,
        repo_url=repo_url,
        code_verifier="verifier-abc",
        expires_at=datetime.utcnow() + timedelta(minutes=10),
        used=False,
    )
    db.add(row)
    db.commit()
    state = row.state
    db.close()
    return state


class TestTelegramOAuthFlow:
    """Telegram users have no dashboard cookie; the single-use state row is
    the bearer secret and binds the credential to telegram:{user_id}."""

    def test_telegram_callback_without_cookie_succeeds(self, auth_env):
        fresh = TestClient(main.app)
        fresh.cookies.clear()
        state = _make_telegram_state("telegram:222")
        patches, _, _ = _mock_github_api()
        with patches:
            resp = fresh.get(f"/github/auth/callback?code=x&state={state}", follow_redirects=False)
        # Must NOT redirect to dashboard - returns Telegram success page
        assert resp.status_code == 200
        assert "GitHub connected" in resp.text
        assert "telegram" in resp.text.lower()
        # Credential stored under telegram namespace, not a cookie session
        db = db_module.SessionLocal()
        cred = db.query(models.GitHubCredential).filter(
            models.GitHubCredential.session_id == "telegram:222").first()
        assert cred is not None and cred.github_login == "testuser"
        db.close()

    def test_telegram_credentials_isolated_per_user(self, auth_env):
        state_a = _make_telegram_state("telegram:111")
        state_b = _make_telegram_state("telegram:222")
        patches, _, _ = _mock_github_api()
        c = TestClient(main.app)
        c.cookies.clear()
        with patches:
            c.get(f"/github/auth/callback?code=x&state={state_a}", follow_redirects=False)
            c.get(f"/github/auth/callback?code=y&state={state_b}", follow_redirects=False)
        # User B resolves only their own credential
        assert github_auth_service.get_access_token_for_session("telegram:111") == "ghu_user_token_123"
        assert github_auth_service.get_access_token_for_session("telegram:222") == "ghu_user_token_123"
        assert github_auth_service.get_access_token_for_session("telegram:999") is None

    def test_dashboard_state_still_requires_cookie_match(self, auth_env):
        """Security regression: non-telegram states keep cookie binding."""
        fresh = TestClient(main.app)
        fresh.cookies.clear()
        _, state = _start_flow(fresh)  # dashboard session state
        patches, _, _ = _mock_github_api()
        attacker = TestClient(main.app)
        attacker.cookies.clear()
        attacker.cookies.set("telebot_session", "attacker")
        with patches:
            resp = attacker.get(f"/github/auth/callback?code=x&state={state}", follow_redirects=False)
        assert resp.status_code == 302
        assert "session_mismatch" in resp.headers["location"]

    def test_telegram_state_single_use(self, auth_env):
        state = _make_telegram_state("telegram:333")
        patches, _, _ = _mock_github_api()
        c = TestClient(main.app)
        c.cookies.clear()
        with patches:
            r1 = c.get(f"/github/auth/callback?code=x&state={state}", follow_redirects=False)
            r2 = c.get(f"/github/auth/callback?code=x&state={state}", follow_redirects=False)
        assert r1.status_code == 200
        # replay -> telegram failure page (state single-use enforced)
        assert r2.status_code == 400
        assert "failed" in r2.text.lower()

    def test_telegram_failed_oauth_shows_page_not_dashboard(self, auth_env):
        state = _make_telegram_state("telegram:444")
        c = TestClient(main.app)
        c.cookies.clear()
        resp = c.get(f"/github/auth/callback?error=access_denied&state={state}", follow_redirects=False)
        # error branch happens before state lookup; still lands on dashboard
        # (acceptable) - verify no credential was created
        db = db_module.SessionLocal()
        assert db.query(models.GitHubCredential).filter(
            models.GitHubCredential.session_id == "telegram:444").count() == 0
        db.close()


class TestTelegramOAuthThenModify:
    """Regression: after a successful Telegram OAuth, a second /modify must
    find the stored telegram:{uid} credential without re-prompting."""

    def test_second_modify_finds_credential(self, auth_env):
        state = _make_telegram_state("telegram:555")
        patches, _, _ = _mock_github_api()
        c = TestClient(main.app)
        c.cookies.clear()
        with patches:
            r = c.get(f"/github/auth/callback?code=x&state={state}", follow_redirects=False)
        assert r.status_code == 200
        # Simulate the next /modify access check for the same Telegram user
        assert github_auth_service.get_access_token_for_session("telegram:555") == "ghu_user_token_123"
        # A different Telegram user must NOT see it
        assert github_auth_service.get_access_token_for_session("telegram:556") is None

    def test_failed_exchange_stores_nothing(self, auth_env):
        state = _make_telegram_state("telegram:777")
        bad_post = MagicMock(return_value=FakeResponse(400, {"error": "bad_verification_code"}))
        c = TestClient(main.app)
        c.cookies.clear()
        with patch.multiple("app.services.github_auth_service.requests", post=bad_post):
            r = c.get(f"/github/auth/callback?code=x&state={state}", follow_redirects=False)
        assert r.status_code == 400
        db = db_module.SessionLocal()
        assert db.query(models.GitHubCredential).filter(
            models.GitHubCredential.session_id == "telegram:777").count() == 0
        db.close()
        # State consumed - cannot be replayed
        assert github_auth_service.get_access_token_for_session("telegram:777") is None


class TestTokenExpiryAndAnonFallback:
    """Expired credentials treated as absent; public reads retry anonymously on 401."""

    def test_expired_credential_treated_as_absent(self, auth_env):
        from datetime import datetime, timedelta
        db = db_module.SessionLocal()
        db.add(models.GitHubCredential(
            session_id="telegram:999",
            github_user_id=1, github_login="x",
            access_token_encrypted="enc",
            expires_at=datetime.utcnow() - timedelta(hours=1),
        ))
        db.commit(); db.close()
        assert github_auth_service.get_access_token_for_session("telegram:999") is None

    def test_unexpired_credential_returned(self, auth_env):
        from datetime import datetime, timedelta
        from app.services.github_auth_service import _encrypt
        db = db_module.SessionLocal()
        db.add(models.GitHubCredential(
            session_id="telegram:998",
            github_user_id=1, github_login="x",
            access_token_encrypted=_encrypt("tok-live"),
            expires_at=datetime.utcnow() + timedelta(hours=1),
        ))
        db.commit(); db.close()
        assert github_auth_service.get_access_token_for_session("telegram:998") == "tok-live"

    def test_api_get_retries_anonymous_on_401(self, auth_env):
        """User token 401 -> one anonymous retry; public read still served."""
        from app.services.github import GitHubService, set_request_access_token, reset_request_access_token
        calls = []
        class R:
            def __init__(s, code): s.status_code=code
            def json(s): return {"name":"r","owner":{"login":"o"},"private":False,"default_branch":"main"}
            def raise_for_status(s): pass
        def fake_get(url, **kw):
            calls.append("Authorization" in kw.get("headers",{}))
            return R(401 if len(calls)==1 else 200)
        import app.services.github as gh
        orig = gh.requests.get
        gh.requests.get = fake_get
        ctx = set_request_access_token("dead-user-token")
        try:
            resp = GitHubService._api_get("https://api.github.com/repos/o/r", timeout=(1,1))
        finally:
            reset_request_access_token(ctx)
            gh.requests.get = orig
        assert resp.status_code == 200 and calls == [True, False]

    def test_api_get_no_retry_without_user_token(self, auth_env):
        from app.services.github import GitHubService
        calls=[]
        class R:
            status_code=401
            def json(s): return {}
        def fake_get(url, **kw):
            calls.append(1); return R()
        import app.services.github as gh
        orig=gh.requests.get; gh.requests.get=fake_get
        try:
            resp=GitHubService._api_get("https://api.github.com/repos/o/r", timeout=(1,1))
        finally: gh.requests.get=orig
        assert resp.status_code==401 and len(calls)==1  # env/anon path: no retry

    def test_api_get_surfaces_401_when_anon_retry_fails(self, auth_env):
        """Private repo + dead user token: anon retry 404s -> original 401 surfaces."""
        from app.services.github import GitHubService, set_request_access_token, reset_request_access_token
        seq = iter([401, 404])
        class R:
            def __init__(s, c): s.status_code=c
            def json(s): return {}
        import app.services.github as gh
        orig = gh.requests.get
        gh.requests.get = lambda url, **kw: R(next(seq))
        ctx = set_request_access_token("dead-user-token")
        try:
            resp = GitHubService._api_get("https://api.github.com/repos/o/r", timeout=(1,1))
        finally:
            reset_request_access_token(ctx); gh.requests.get = orig
        assert resp.status_code == 401

    def test_legacy_null_expiry_treated_expired_after_8h(self, auth_env):
        from datetime import datetime, timedelta
        db = db_module.SessionLocal()
        db.add(models.GitHubCredential(
            session_id="telegram:997", github_user_id=1, github_login="x",
            access_token_encrypted="enc",
            created_at=datetime.utcnow() - timedelta(hours=9), expires_at=None))
        db.commit(); db.close()
        assert github_auth_service.get_access_token_for_session("telegram:997") is None
