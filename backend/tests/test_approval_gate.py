"""Hard approval gate tests: /commit/create requires an approved,
session-owned, diff-matching modification record. Git ops are mocked."""
import uuid
import pytest
from unittest.mock import patch
from fastapi.testclient import TestClient

REPO = "https://github.com/octocat/Hello-World"
PREVIEW = '{"index.html": {"old": "a", "new": "b"}}'


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.delenv("TELEGRAM_SECRET_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_ALLOWED_USER_IDS", raising=False)
    monkeypatch.delenv("TELEBOT_API_KEY", raising=False)
    # Avoid real GitHub call when resolving default branch
    from app.services.github import GitHubService
    monkeypatch.setattr(GitHubService, "get_repository_info",
                        staticmethod(lambda o, r: {"default_branch": "main"}))
    import main
    # main.py loads .env at import; ensure the API key stays unset for tests
    # that exercise the gate (the dedicated API-key test sets it explicitly).
    monkeypatch.delenv("TELEBOT_API_KEY", raising=False)
    from app.db.database import engine as _eng, Base as _Base
    from app.db import models as _m  # noqa: F401
    _Base.metadata.create_all(bind=_eng)
    return TestClient(main.app)


def _sid():
    return "ag-" + uuid.uuid4().hex[:8]


def _record(client, sid, **kw):
    payload = {"repository_url": REPO, "change_request": "change title",
               "preview": PREVIEW, "target_files": ["index.html"]}
    payload.update(kw)
    return client.post("/api/advanced/modifications", cookies={"telebot_session": sid},
                       json=payload).json()["record"]


def _approve(client, sid, rid):
    return client.post(f"/api/advanced/modifications/{rid}/decision",
                       cookies={"telebot_session": sid},
                       json={"decision": "approve"})


def _commit(client, sid, rid=None, **over):
    body = {"repository_url": REPO, "change_request": "change title",
            "target_files": ["index.html"], "risk_level": "Low",
            "preview": PREVIEW, "validation_status": "READY",
            "modification_id": rid}
    body.update(over)
    return client.post("/commit/create", cookies={"telebot_session": sid}, json=body)


FAKE_COMMIT = {"commit_id": "c-1", "git_sha": "abc123", "timestamp": "t",
               "status": "committed", "message": "m", "pushed": False}


def test_missing_modification_id_rejected(client):
    r = _commit(client, _sid())
    assert r.status_code == 400
    assert "modification_id" in r.json()["detail"]


def test_pending_cannot_commit(client):
    sid = _sid()
    rec = _record(client, sid)
    with patch("main.CommitService.create_commit", return_value=FAKE_COMMIT) as m:
        r = _commit(client, sid, rec["record_id"])
    assert r.status_code == 409 and "not approved" in r.json()["detail"]
    m.assert_not_called()


def test_rejected_cannot_commit(client):
    sid = _sid()
    rec = _record(client, sid)
    client.post(f"/api/advanced/modifications/{rec['record_id']}/decision",
                cookies={"telebot_session": sid}, json={"decision": "reject", "reason": "no"})
    with patch("main.CommitService.create_commit", return_value=FAKE_COMMIT) as m:
        r = _commit(client, sid, rec["record_id"])
    assert r.status_code == 409 and "rejected" in r.json()["detail"].lower()
    m.assert_not_called()


def test_wrong_session_cannot_commit(client):
    sid, other = _sid(), _sid()
    rec = _record(client, sid)
    _approve(client, sid, rec["record_id"])
    with patch("main.CommitService.create_commit", return_value=FAKE_COMMIT) as m:
        r = _commit(client, other, rec["record_id"])
    assert r.status_code == 404
    m.assert_not_called()


def test_wrong_repository_cannot_commit(client):
    sid = _sid()
    rec = _record(client, sid)
    _approve(client, sid, rec["record_id"])
    with patch("main.CommitService.create_commit", return_value=FAKE_COMMIT) as m:
        r = _commit(client, sid, rec["record_id"],
                    repository_url="https://github.com/octocat/Spoon-Knife")
    assert r.status_code == 409 and "Repository" in r.json()["detail"]
    m.assert_not_called()


def test_modified_diff_after_approval_cannot_commit(client):
    sid = _sid()
    rec = _record(client, sid)
    _approve(client, sid, rec["record_id"])
    with patch("main.CommitService.create_commit", return_value=FAKE_COMMIT) as m:
        r = _commit(client, sid, rec["record_id"], preview='{"evil": true}')
    assert r.status_code == 409 and "diff" in r.json()["detail"].lower()
    m.assert_not_called()


def test_wrong_target_files_cannot_commit(client):
    sid = _sid()
    rec = _record(client, sid)
    _approve(client, sid, rec["record_id"])
    with patch("main.CommitService.create_commit", return_value=FAKE_COMMIT) as m:
        r = _commit(client, sid, rec["record_id"], target_files=["other.py"])
    assert r.status_code == 409
    m.assert_not_called()


def test_branch_mismatch_cannot_commit(client):
    sid = _sid()
    rec = _record(client, sid)  # branch resolved to "main"
    _approve(client, sid, rec["record_id"])
    with patch("main.CommitService.create_commit", return_value=FAKE_COMMIT) as m:
        r = _commit(client, sid, rec["record_id"], branch="dev")
    assert r.status_code == 409 and "Branch" in r.json()["detail"]
    m.assert_not_called()


def test_approved_commit_succeeds_and_marks_record(client):
    sid = _sid()
    rec = _record(client, sid)
    _approve(client, sid, rec["record_id"])
    with patch("main.CommitService.create_commit", return_value=FAKE_COMMIT):
        r = _commit(client, sid, rec["record_id"], branch="main")
    assert r.status_code == 200 and r.json()["success"] is True
    # record now committed
    lst = client.get("/api/advanced/modifications", cookies={"telebot_session": sid}).json()["records"]
    row = next(x for x in lst if x["record_id"] == rec["record_id"])
    assert row["status"] == "committed" and row["commit_sha"] == "abc123"


def test_duplicate_commit_rejected(client):
    sid = _sid()
    rec = _record(client, sid)
    _approve(client, sid, rec["record_id"])
    with patch("main.CommitService.create_commit", return_value=FAKE_COMMIT):
        assert _commit(client, sid, rec["record_id"]).status_code == 200
        r2 = _commit(client, sid, rec["record_id"])
    assert r2.status_code == 409 and "committed" in r2.json()["detail"].lower()


def test_commit_failure_releases_claim(client):
    sid = _sid()
    rec = _record(client, sid)
    _approve(client, sid, rec["record_id"])
    with patch("main.CommitService.create_commit", side_effect=ValueError("git failed")):
        r = _commit(client, sid, rec["record_id"])
    assert r.status_code == 400
    # claim released -> still approved, retryable
    with patch("main.CommitService.create_commit", return_value=FAKE_COMMIT):
        r2 = _commit(client, sid, rec["record_id"])
    assert r2.status_code == 200


def test_api_key_still_enforced(client, monkeypatch):
    monkeypatch.setenv("TELEBOT_API_KEY", "secret-key")
    sid = _sid()
    rec = _record(client, sid)
    _approve(client, sid, rec["record_id"])
    # no API key header -> 401 even with valid approval
    r = _commit(client, sid, rec["record_id"])
    assert r.status_code == 401
    # correct key passes the gate
    body = {"repository_url": REPO, "change_request": "change title",
            "target_files": ["index.html"], "risk_level": "Low",
            "preview": PREVIEW, "validation_status": "READY",
            "modification_id": rec["record_id"]}
    with patch("main.CommitService.create_commit", return_value=FAKE_COMMIT):
        ok = client.post("/commit/create", cookies={"telebot_session": sid},
                         json=body, headers={"X-API-Key": "secret-key"})
    assert ok.status_code == 200
