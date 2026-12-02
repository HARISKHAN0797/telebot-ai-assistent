"""Health-score semantics and GitHub error-mapping tests."""
import uuid
import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("TELEBOT_ADMIN_SESSION_IDS", "admin-session-1")
    monkeypatch.delenv("TELEGRAM_SECRET_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_ALLOWED_USER_IDS", raising=False)
    monkeypatch.delenv("TELEBOT_API_KEY", raising=False)
    import main
    return TestClient(main.app)


def _sid():
    return "h-" + uuid.uuid4().hex[:8]


def _seed(session, categories_statuses):
    from app.services import activity_service
    for cat, status in categories_statuses:
        activity_service.log_event(category=cat, event_type="e", status=status,
                                   description="x", session_id=session)


def test_health_zero_events(client):
    sid = _sid()
    r = client.get("/api/advanced/health", cookies={"telebot_session": sid})
    assert r.status_code == 200
    d = r.json()
    assert d["score"] is None and d["assessment"] == "insufficient_data"


def test_health_insufficient_events(client):
    sid = _sid()
    _seed(sid, [("repository", "success")] * 2)
    d = client.get("/api/advanced/health", cookies={"telebot_session": sid}).json()
    assert d["assessment"] == "limited" and d["events_analyzed"] == 2


def test_health_partial_data(client):
    sid = _sid()
    _seed(sid, [("repository", "success")] * 6)  # >=5 events, no validation/security
    d = client.get("/api/advanced/health", cookies={"telebot_session": sid}).json()
    assert d["assessment"] == "limited"
    assert "validation" in d["missing_metrics"]


def test_health_full_data(client):
    sid = _sid()
    _seed(sid, [("repository", "success")] * 4 + [("validation", "success"), ("security", "success")])
    d = client.get("/api/advanced/health", cookies={"telebot_session": sid}).json()
    assert d["assessment"] == "full" and isinstance(d["score"], int)
    assert d["missing_metrics"] == []


def test_health_missing_metrics_listed(client):
    sid = _sid()
    _seed(sid, [("validation", "success")] * 5)  # signals but no security
    d = client.get("/api/advanced/health", cookies={"telebot_session": sid}).json()
    assert d["assessment"] == "full"
    assert "security" in d["missing_metrics"]


def test_github_error_mapping():
    from app.api_advanced import _github_error_status
    assert _github_error_status(Exception("Repository o/r not found or does not exist")) == 404
    assert _github_error_status(Exception("GitHub API rate limit exceeded")) == 429
    assert _github_error_status(Exception("Request timeout - no response")) == 504
    assert _github_error_status(Exception("Invalid GitHub repository URL format")) == 400
    assert _github_error_status(Exception("connection reset by peer")) == 502


def test_intelligence_invalid_url_400(client):
    r = client.get("/api/advanced/intelligence?repo_url=notaurl")
    assert r.status_code == 400


def test_intelligence_missing_param_422(client):
    assert client.get("/api/advanced/intelligence").status_code == 422


def test_nonexistent_repo_404(client):
    r = client.get("/api/advanced/intelligence?repo_url=https://github.com/definitely-not-real-org-zz/none-123")
    assert r.status_code in (404, 502, 429)  # 404 expected; rate-limit/outage tolerated
