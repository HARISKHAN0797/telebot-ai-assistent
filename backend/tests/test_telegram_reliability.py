"""Telegram reliability tests - dedup, ack, error notification (mocked)."""
import pytest
from unittest.mock import patch, MagicMock

import main


def test_duplicate_update_id_skipped():
    main._processed_update_ids.clear()
    assert main._is_duplicate_update(1001) is False
    assert main._is_duplicate_update(1001) is True
    assert main._is_duplicate_update(1002) is False
    main._processed_update_ids.clear()


def test_duplicate_update_none_allowed():
    assert main._is_duplicate_update(None) is False
    assert main._is_duplicate_update(None) is False


def test_processed_update_store_bounded():
    main._processed_update_ids.clear()
    for i in range(main._PROCESSED_UPDATE_LIMIT + 50):
        main._is_duplicate_update(i)
    assert len(main._processed_update_ids) <= main._PROCESSED_UPDATE_LIMIT
    assert main._is_duplicate_update(0) is False  # evicted
    main._processed_update_ids.clear()


def test_slow_command_sends_ack(monkeypatch):
    sent = []
    monkeypatch.setattr(main.TelegramService, "send_message",
                        lambda text, chat_id=None, reply_markup=None: sent.append(text) or {"ok": True})
    monkeypatch.setattr(main.TelegramService, "process_command",
                        lambda **kw: {"success": True, "message": "done"})
    monkeypatch.setattr(main.activity_service, "log_event", lambda **kw: None)
    main._processed_update_ids.clear()
    main.process_telegram_command_background(1, "u", 5, "/modify", "add x", update_id=2001)
    assert sent[0].startswith("⏳ Request received")
    assert sent[-1] == "done"
    main._processed_update_ids.clear()


def test_normal_command_no_ack(monkeypatch):
    sent = []
    monkeypatch.setattr(main.TelegramService, "send_message",
                        lambda text, chat_id=None, reply_markup=None: sent.append(text) or {"ok": True})
    monkeypatch.setattr(main.TelegramService, "process_command",
                        lambda **kw: {"success": True, "message": "hi"})
    monkeypatch.setattr(main.activity_service, "log_event", lambda **kw: None)
    main._processed_update_ids.clear()
    main.process_telegram_command_background(1, "u", 5, "/status", None, update_id=2002)
    assert sent == ["hi"]
    main._processed_update_ids.clear()


def test_handler_exception_notifies_user(monkeypatch):
    sent = []
    monkeypatch.setattr(main.TelegramService, "send_message",
                        lambda text, chat_id=None, reply_markup=None: sent.append(text) or {"ok": True})
    def boom(**kw):
        raise RuntimeError("boom")
    monkeypatch.setattr(main.TelegramService, "process_command", boom)
    main._processed_update_ids.clear()
    main.process_telegram_command_background(1, "u", 5, "/status", None, update_id=2003)
    assert any("went wrong" in t for t in sent)
    main._processed_update_ids.clear()


def test_duplicate_update_not_processed_twice(monkeypatch):
    calls = []
    monkeypatch.setattr(main.TelegramService, "send_message", lambda **kw: {"ok": True})
    monkeypatch.setattr(main.TelegramService, "process_command",
                        lambda **kw: calls.append(1) or {"success": True, "message": "x"})
    monkeypatch.setattr(main.activity_service, "log_event", lambda **kw: None)
    main._processed_update_ids.clear()
    main.process_telegram_command_background(1, "u", 5, "/status", None, update_id=2004)
    main.process_telegram_command_background(1, "u", 5, "/status", None, update_id=2004)
    assert len(calls) == 1
    main._processed_update_ids.clear()


def test_github_access_public_repo_no_credential_ok(monkeypatch):
    from app.services import telegram_service as ts
    monkeypatch.setattr(ts.github_auth_service, "get_access_token_for_session", lambda s: None)
    monkeypatch.setattr(ts.GitHubService, "extract_owner_repo_from_url", lambda u: ("o", "r"))
    monkeypatch.setattr(ts.GitHubService, "get_repository_info", lambda o, r: {"private": False})
    assert ts.TelegramService._github_access_check(42, "https://github.com/o/r") is None


def test_github_access_private_repo_no_credential_returns_auth_button(monkeypatch):
    from app.services import telegram_service as ts
    monkeypatch.setattr(ts.github_auth_service, "get_access_token_for_session", lambda s: None)
    monkeypatch.setattr(ts.GitHubService, "extract_owner_repo_from_url", lambda u: ("o", "r"))
    monkeypatch.setattr(ts.GitHubService, "get_repository_info", lambda o, r: {"private": True})
    monkeypatch.setattr(ts.github_auth_service, "create_authorization",
                        lambda sid, url: "https://github.com/login/oauth/authorize?state=x")
    out = ts.TelegramService._github_access_check(42, "https://github.com/o/r")
    assert out["success"] is False
    assert "authorize" in out["message"].lower()
    assert out["reply_markup"]["inline_keyboard"][0][0]["url"].startswith("https://github.com/")


def test_github_access_private_repo_with_credential_ok(monkeypatch):
    from app.services import telegram_service as ts
    monkeypatch.setattr(ts.github_auth_service, "get_access_token_for_session", lambda s: "tok")
    monkeypatch.setattr(ts.GitHubService, "extract_owner_repo_from_url", lambda u: ("o", "r"))
    monkeypatch.setattr(ts.GitHubService, "get_repository_info", lambda o, r: {"private": True})
    assert ts.TelegramService._github_access_check(42, "https://github.com/o/r") is None


def test_github_access_inaccessible_with_credential_explains_installation(monkeypatch):
    from app.services import telegram_service as ts
    monkeypatch.setattr(ts.github_auth_service, "get_access_token_for_session", lambda s: "tok")
    monkeypatch.setattr(ts.GitHubService, "extract_owner_repo_from_url", lambda u: ("o", "r"))
    def boom(o, r): raise ValueError("404")
    monkeypatch.setattr(ts.GitHubService, "get_repository_info", boom)
    out = ts.TelegramService._github_access_check(42, "https://github.com/o/r")
    assert out["success"] is False
    assert "installation" in out["message"] or "permission" in out["message"]
    assert "reply_markup" not in out


def test_open_access_when_no_allowlist(monkeypatch):
    from app.services import telegram_service as ts
    monkeypatch.delenv("TELEGRAM_ALLOWED_USER_IDS", raising=False)
    assert ts.TelegramService.is_user_authorized(111)
    assert ts.TelegramService.is_user_authorized(999999)


def test_sessions_isolated_between_users():
    from app.services import telegram_service as ts
    ts.TelegramService._user_sessions.clear()
    s1 = ts.TelegramService.get_or_create_session(101, "alice")
    s2 = ts.TelegramService.get_or_create_session(202, "bob")
    ts.TelegramService.update_session_repository(101, "https://github.com/o/repoA")
    assert s1["active_repository"].endswith("repoA")
    assert "active_repository" not in s2 or s2.get("active_repository") != s1["active_repository"]
    ts.TelegramService._user_sessions.clear()


def test_rate_limit_ai_bucket():
    from app.services import telegram_service as ts
    ts.TelegramService._rate_buckets.clear()
    uid = 31337
    # ai bucket: 5 per hour
    for _ in range(5):
        assert ts.TelegramService._check_rate_limit(uid, "ai") is True
    assert ts.TelegramService._check_rate_limit(uid, "ai") is False
    # other user unaffected
    assert ts.TelegramService._check_rate_limit(uid + 1, "ai") is True
    ts.TelegramService._rate_buckets.clear()


def test_rate_limit_general_bucket(monkeypatch):
    from app.services import telegram_service as ts
    ts.TelegramService._rate_buckets.clear()
    calls = []
    monkeypatch.setattr(ts.TelegramService, "handle_status_command",
                        lambda u, a=None: {"success": True, "message": "ok"})
    monkeypatch.setattr(ts.TelegramService, "get_or_create_session",
                        lambda u, username=None: {"expired_notice": False})
    # general bucket is 120/min - simulate by calling _check_rate_limit directly is enough;
    # verify process_command returns rate-limit message after exhausting general bucket
    uid = 777
    for _ in range(120):
        ts.TelegramService._check_rate_limit(uid, "general")
    out = ts.TelegramService.process_command(uid, "u", "/status", None)
    assert out["success"] is False and "too quickly" in out["message"]
    ts.TelegramService._rate_buckets.clear()


def test_user_a_and_user_b_both_allowed_open_mode(monkeypatch):
    """Two different Telegram users both pass authorization in open mode."""
    from app.services import telegram_service as ts
    monkeypatch.delenv("TELEGRAM_ALLOWED_USER_IDS", raising=False)
    for uid in (111, 222):
        assert ts.TelegramService.is_user_authorized(uid) is True


def test_explicit_allowlist_still_restricts(monkeypatch):
    """When TELEGRAM_ALLOWED_USER_IDS is explicitly set, it is enforced."""
    from app.services import telegram_service as ts
    monkeypatch.setenv("TELEGRAM_ALLOWED_USER_IDS", "111")
    assert ts.TelegramService.is_user_authorized(111) is True
    assert ts.TelegramService.is_user_authorized(222) is False


def test_modify_public_repo_allowed_for_any_user(monkeypatch):
    """User B can run /modify flow checks on a public repo without GitHub auth."""
    from app.services import telegram_service as ts
    monkeypatch.delenv("TELEGRAM_ALLOWED_USER_IDS", raising=False)
    monkeypatch.setattr(ts.github_auth_service, "get_access_token_for_session", lambda s: None)
    monkeypatch.setattr(ts.GitHubService, "extract_owner_repo_from_url", lambda u: ("o", "r"))
    monkeypatch.setattr(ts.GitHubService, "get_repository_info", lambda o, r: {"private": False})
    assert ts.TelegramService.is_user_authorized(555) is True
    assert ts.TelegramService._github_access_check(555, "https://github.com/o/r") is None


def test_github_credentials_isolated_per_user(monkeypatch):
    """Each telegram user maps to a distinct credential namespace."""
    seen = []
    from app.services import telegram_service as ts
    monkeypatch.setattr(ts.github_auth_service, "get_access_token_for_session",
                        lambda s: seen.append(s) or ("tok-A" if "101" in s else "tok-B"))
    monkeypatch.setattr(ts.GitHubService, "extract_owner_repo_from_url", lambda u: ("o", "r"))
    monkeypatch.setattr(ts.GitHubService, "get_repository_info", lambda o, r: {"private": True})
    ts.TelegramService._github_access_check(101, "https://github.com/o/r")
    ts.TelegramService._github_access_check(202, "https://github.com/o/r")
    assert seen == ["telegram:101", "telegram:202"]


def test_cross_user_pending_changes_isolated():
    """User B cannot see/commit User A's pending modification session data."""
    from app.services import telegram_service as ts
    ts.TelegramService._user_sessions.clear()
    ts.TelegramService.get_or_create_session(111, "a")
    ts.TelegramService.update_session_repository(111, "https://github.com/o/priv")
    ts.TelegramService.update_session_changes(111, {"all_changes": [{"file": "x.py", "new": "y"}]})
    sa = ts.TelegramService.get_or_create_session(111)
    sb = ts.TelegramService.get_or_create_session(222)
    assert sa.get("latest_changes") is not None
    assert sb.get("latest_changes") is None
    assert sb.get("active_repository") is None
    ts.TelegramService._user_sessions.clear()


def test_private_repo_blocked_without_oauth_for_any_user():
    """User B gets auth-required (not silent allow) on private repo, no credential."""
    from app.services import telegram_service as ts
    monkey = __import__("pytest").MonkeyPatch()
    monkey.setattr(ts.github_auth_service, "get_access_token_for_session", lambda s: None)
    monkey.setattr(ts.GitHubService, "extract_owner_repo_from_url", lambda u: ("o", "r"))
    monkey.setattr(ts.GitHubService, "get_repository_info", lambda o, r: {"private": True})
    monkey.setattr(ts.github_auth_service, "create_authorization", lambda sid, url: "https://github.com/login/oauth/authorize?state=z")
    out = ts.TelegramService._github_access_check(222, "https://github.com/o/r")
    assert out["success"] is False and "reply_markup" in out
    monkey.undo()


def test_repo_command_checks_github_access(monkeypatch):
    """ /repo on private repo without credential returns auth response, not analysis. """
    from app.services import telegram_service as ts
    monkeypatch.delenv("TELEGRAM_ALLOWED_USER_IDS", raising=False)
    monkeypatch.setattr(ts.github_auth_service, "get_access_token_for_session", lambda s: None)
    monkeypatch.setattr(ts.GitHubService, "extract_owner_repo_from_url", lambda u: ("o", "r"))
    monkeypatch.setattr(ts.GitHubService, "get_repository_info", lambda o, r: {"private": True})
    monkeypatch.setattr(ts.github_auth_service, "create_authorization", lambda sid, url: "https://x")
    ts.TelegramService._user_sessions.clear()
    out = ts.TelegramService.handle_repo_command(222, "https://github.com/o/r")
    assert out["success"] is False and "reply_markup" in out
    ts.TelegramService._user_sessions.clear()


def test_process_command_binds_telegram_credential_context(monkeypatch):
    """Real entry path: process_command must set the request-scoped GitHub
    token to telegram:{uid}'s credential for the whole dispatch - this is the
    path the legacy webhook uses without main.py's background wrapper."""
    from app.services import telegram_service as ts
    from app.services import github as gh
    from app.services import github_auth_service as ga

    seen = {}
    def spy_inner(user_id, username, command, arguments):
        seen["token"] = gh._request_access_token.get()
        return {"success": True, "message": "ok"}
    monkeypatch.setattr(ts.TelegramService, "_process_command_inner", staticmethod(spy_inner))
    monkeypatch.setattr(ga, "get_access_token_for_session",
                        lambda sid: "user-token-abc" if sid == "telegram:777" else None)
    ts.TelegramService._user_sessions.clear()
    out = ts.TelegramService.process_command(777, "u", "/status", None)
    assert out["success"] is True
    assert seen["token"] == "user-token-abc"
    # context is reset after dispatch
    assert gh._request_access_token.get() in (None, False)
    ts.TelegramService._user_sessions.clear()


def test_process_command_no_credential_leaves_context_empty(monkeypatch):
    from app.services import telegram_service as ts
    from app.services import github as gh
    from app.services import github_auth_service as ga
    seen = {}
    def spy_inner(user_id, username, command, arguments):
        seen["token"] = gh._request_access_token.get()
        return {"success": True, "message": "ok"}
    monkeypatch.setattr(ts.TelegramService, "_process_command_inner", staticmethod(spy_inner))
    monkeypatch.setattr(ga, "get_access_token_for_session", lambda sid: None)
    ts.TelegramService._user_sessions.clear()
    ts.TelegramService.process_command(888, "u", "/status", None)
    assert seen["token"] in (None, False)
    ts.TelegramService._user_sessions.clear()
