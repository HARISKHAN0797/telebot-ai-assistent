"""Phase 5/7/10 endpoint tests: modification records, report, test-inventory."""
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
    # Other test modules may have re-pointed the DB engine via reset_database;
    # ensure the currently-bound database has the schema before testing.
    from app.db.database import engine as _eng, Base as _Base
    from app.db import models as _m  # noqa: F401
    _Base.metadata.create_all(bind=_eng)
    return TestClient(main.app)


SID = "m-" + uuid.uuid4().hex[:8]
C = {"telebot_session": SID}


def test_modification_record_lifecycle(client):
    r = client.post("/api/advanced/modifications", cookies=C, json={
        "repository_url": "https://github.com/o/r", "change_request": "x",
        "provider": "openrouter", "model": "m", "risk_level": "Low"})
    assert r.status_code == 200
    rec = r.json()["record"]
    assert rec["status"] == "pending" and rec["record_id"].startswith("mod-")

    # list shows it
    lst = client.get("/api/advanced/modifications", cookies=C).json()["records"]
    assert any(x["record_id"] == rec["record_id"] for x in lst)

    # approve
    d = client.post(f"/api/advanced/modifications/{rec['record_id']}/decision",
                    cookies=C, json={"decision": "approve", "reason": "looks good"})
    assert d.status_code == 200 and d.json()["record"]["status"] == "approved"

    # double decision rejected
    d2 = client.post(f"/api/advanced/modifications/{rec['record_id']}/decision",
                     cookies=C, json={"decision": "reject"})
    assert d2.status_code == 409


def test_modification_isolation(client):
    other = "m-" + uuid.uuid4().hex[:8]
    r = client.post("/api/advanced/modifications", cookies={"telebot_session": other},
                    json={"repository_url": "https://github.com/o/r2"})
    rid = r.json()["record"]["record_id"]
    # different session cannot decide
    d = client.post(f"/api/advanced/modifications/{rid}/decision",
                    cookies=C, json={"decision": "approve"})
    assert d.status_code == 404
    # invalid decision value
    d2 = client.post(f"/api/advanced/modifications/{rid}/decision",
                     cookies={"telebot_session": other}, json={"decision": "maybe"})
    assert d2.status_code == 400


def test_report_bundle_and_csv(client):
    from app.services import activity_service
    activity_service.log_event(category="repository", event_type="analysis_completed",
                               status="success", description="x", session_id=SID)
    r = client.get("/api/advanced/report?days=7", cookies=C)
    assert r.status_code == 200 and r.json()["total_events"] >= 1
    csv = client.get("/api/advanced/report.csv?days=7", cookies=C)
    assert csv.status_code == 200 and "event_type" in csv.text


def test_test_inventory_bad_url(client):
    r = client.get("/api/advanced/test-inventory?repo_url=notaurl")
    assert r.status_code == 400
