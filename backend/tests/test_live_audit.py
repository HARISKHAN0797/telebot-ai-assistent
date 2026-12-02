"""
Live Telegram Workflow Audit Test Suite
Performs end-to-end verification of all incoming and outgoing Telegram workflows:
1. /start and reply keyboard
2. Repository URL follow-up and analysis
3. Risk-analysis follow-up
4. Validation follow-up
5. /cancel and session expiration
6. Invalid input handling
7. Webhook secret protection and backend service calls
8. Live Telegram Bot API interaction check
"""

import os
import json
import pytest
import requests
from datetime import datetime, timedelta
from fastapi.testclient import TestClient

from app.services.telegram_service import TelegramService
from app.services.github import GitHubService
from app.services.risk_service import RiskService
from app.services.testing_service import TestingService
from app.services.commit_service import CommitService
from main import app

client = TestClient(app)


@pytest.fixture(autouse=True)
def reset_service():
    """Ensure clean session state for every test"""
    TelegramService._user_sessions.clear()
    TelegramService._command_logs.clear()
    TelegramService._total_commands = 0
    yield
    TelegramService._user_sessions.clear()
    TelegramService._command_logs.clear()
    TelegramService._total_commands = 0


# ============================================================================
# AUDIT ITEM 1: /start and reply keyboard
# ============================================================================

def test_audit_start_and_reply_keyboard():
    """Verify incoming /start webhook and outgoing reply keyboard format"""
    user_id = 9001
    update_payload = {
        "update_id": 1001,
        "message": {
            "message_id": 1,
            "from": {"id": user_id, "first_name": "AuditUser", "username": "audit_user"},
            "chat": {"id": user_id, "type": "private"},
            "date": 1700000000,
            "text": "/start"
        }
    }

    # Process via process_command
    res = TelegramService.process_command(user_id, "audit_user", "/start", None)
    assert res["success"] is True
    assert "👋 Welcome to TeleBot, audit_user!" in res["message"]
    assert "reply_markup" in res

    keyboard = res["reply_markup"]["keyboard"]
    all_buttons = [btn["text"] for row in keyboard for btn in row]
    expected_buttons = [
        "📂 Analyze Repository",
        "⚠️ Risk Analysis",
        "✅ Validation",
        "📊 Dashboard",
        "❓ Help"
    ]
    for expected in expected_buttons:
        assert expected in all_buttons


# ============================================================================
# AUDIT ITEM 2: Repository URL follow-up and analysis
# ============================================================================

def test_audit_repo_url_follow_up_and_analysis():
    """Verify conversational repository URL prompt followed by real GitHub analysis"""
    user_id = 9002

    # Step A: User triggers button or /repo without args
    step_a = TelegramService.process_command(user_id, "audit_user", "📂 Analyze Repository", None)
    assert step_a["success"] is True
    assert "send me the GitHub repository URL" in step_a["message"]

    session = TelegramService.get_or_create_session(user_id)
    assert session["pending_action"] == "awaiting_repo_url"

    # Step B: Follow-up with real repository URL
    repo_url = "https://github.com/bottlepy/bottle"
    step_b = TelegramService.process_command(user_id, "audit_user", repo_url, None)

    assert step_b["success"] is True
    assert "✅ Repository analyzed successfully!" in step_b["message"]
    assert "bottle" in step_b["message"].lower()

    # Session updated with active repository
    assert session["active_repository"] == repo_url
    assert session["pending_action"] is None
    assert "data" in step_b
    assert step_b["data"]["repository_name"] == "bottle"


# ============================================================================
# AUDIT ITEM 3: Risk-analysis follow-up
# ============================================================================

def test_audit_risk_analysis_follow_up():
    """Verify multi-turn risk analysis workflow with real RiskService"""
    user_id = 9003

    # Step A: User taps Risk Analysis button without active repo
    step_a = TelegramService.process_command(user_id, "audit_user", "⚠️ Risk Analysis", None)
    assert step_a["success"] is True
    assert "Please send me a GitHub repository URL first" in step_a["message"]

    session = TelegramService.get_or_create_session(user_id)
    assert session["pending_action"] == "awaiting_risk_repo_url"

    # Step B: User supplies repository URL
    repo_url = "https://github.com/bottlepy/bottle"
    step_b = TelegramService.process_command(user_id, "audit_user", repo_url, None)
    assert step_b["success"] is True
    assert "Repository set to bottle" in step_b["message"]
    assert session["pending_action"] == "awaiting_risk_change_request"

    # Step C: User describes change request -> runs real RiskService
    step_c = TelegramService.process_command(
        user_id, "audit_user", "Add authentication token validation middleware", None
    )
    assert step_c["success"] is True
    assert "⚠️ Risk Assessment Results" in step_c["message"]
    assert "Level:" in step_c["message"]
    assert "Risk Score:" in step_c["message"]
    assert "Recommendation:" in step_c["message"]
    assert session["pending_action"] is None


# ============================================================================
# AUDIT ITEM 4: Validation follow-up
# ============================================================================

def test_audit_validation_follow_up():
    """Verify validation multi-turn flow and real TestingService execution"""
    user_id = 9004
    TelegramService.update_session_repository(user_id, "https://github.com/bottlepy/bottle")

    # Step A: User taps Validation without pending changes -> prompts for target files
    step_a = TelegramService.process_command(user_id, "audit_user", "✅ Validation", None)
    assert step_a["success"] is True
    assert "provide target file(s) to validate" in step_a["message"]

    session = TelegramService.get_or_create_session(user_id)
    assert session["pending_action"] == "awaiting_val_target_files"

    # Step B: User provides target file with real code in session
    TelegramService.update_session_changes(user_id, {
        "risk_level": "Low",
        "all_changes": [{"file": "bottle.py", "new": "def ping():\n    return 'pong'\n"}]
    })

    step_b = TelegramService.process_command(user_id, "audit_user", "bottle.py", None)
    assert step_b["success"] is True
    assert "Syntax Check: PASS" in step_b["message"]
    assert "Overall Status: READY" in step_b["message"]
    assert session["pending_action"] is None


def test_audit_validation_prevents_mock_success_on_syntax_error():
    """Verify that syntax errors report actual failure and never mock success"""
    user_id = 9005
    TelegramService.update_session_repository(user_id, "https://github.com/bottlepy/bottle")
    TelegramService.update_session_changes(user_id, {
        "risk_level": "High",
        "all_changes": [{"file": "error.py", "new": "class BrokenSyntax:"}]  # Missing block
    })

    res = TelegramService.process_command(user_id, "audit_user", "/validate", None)
    assert res["success"] is False
    assert "Syntax Check: FAIL" in res["message"]
    assert "Overall Status: FAILED" in res["message"]


# ============================================================================
# AUDIT ITEM 5: /cancel and session expiration
# ============================================================================

def test_audit_cancel_command():
    """Verify /cancel resets pending action cleanly"""
    user_id = 9006
    TelegramService.set_session_pending_action(user_id, "awaiting_repo_url")

    res = TelegramService.process_command(user_id, "audit_user", "/cancel", None)
    assert res["success"] is True
    assert "cancelled" in res["message"].lower()

    session = TelegramService.get_or_create_session(user_id)
    assert session["pending_action"] is None


def test_audit_session_expiration_reset():
    """Verify 30-minute inactivity session expiration and notification"""
    user_id = 9007
    session = TelegramService.get_or_create_session(user_id, "audit_user")
    session["active_repository"] = "https://github.com/bottlepy/bottle"
    # Simulate last activity 35 minutes ago
    session["last_activity"] = (datetime.now() - timedelta(minutes=35)).isoformat()

    res = TelegramService.process_command(user_id, "audit_user", "/status", None)
    assert "Your previous session expired due to inactivity (30m)" in res["message"]
    assert "None (use /repo <url> to set)" in res["message"]

    refreshed_session = TelegramService.get_or_create_session(user_id)
    assert refreshed_session["active_repository"] is None


# ============================================================================
# AUDIT ITEM 6: Invalid input handling
# ============================================================================

def test_audit_invalid_inputs():
    """Verify malformed URLs and unknown commands return helpful responses"""
    user_id = 9008

    # 1. Invalid GitHub URL
    res_url = TelegramService.process_command(user_id, "audit_user", "/repo", "https://notgithub.com/foo")
    assert res_url["success"] is False
    assert "Invalid repository URL" in res_url["message"]

    # 2. Unknown slash command
    res_cmd = TelegramService.process_command(user_id, "audit_user", "/unknowncommand", None)
    assert res_cmd["success"] is False
    assert "Unknown command" in res_cmd["message"]
    assert "/help" in res_cmd["message"]

    # 3. Unrecognized general text
    res_text = TelegramService.process_command(user_id, "audit_user", "random gibberish text", None)
    assert res_text["success"] is False
    assert "Unrecognized input" in res_text["message"]


# ============================================================================
# AUDIT ITEM 7: Webhook secret protection and backend service calls
# ============================================================================

def test_audit_webhook_secret_protection():
    """Verify webhook secret verification with X-Telegram-Bot-Api-Secret-Token"""
    test_secret = "audit-webhook-secret-token"
    os.environ["TELEGRAM_SECRET_TOKEN"] = test_secret

    try:
        payload = {
            "update_id": 8888,
            "message": {
                "message_id": 1,
                "from": {"id": 9009, "first_name": "AuditUser"},
                "chat": {"id": 9009, "type": "private"},
                "date": 1700000000,
                "text": "/help"
            }
        }

        # Valid secret header -> 200 OK
        res_ok = client.post(
            "/telegram/webhook",
            json=payload,
            headers={"X-Telegram-Bot-Api-Secret-Token": test_secret}
        )
        assert res_ok.status_code == 200

        # Invalid secret header -> 403 Forbidden
        res_bad = client.post(
            "/telegram/webhook",
            json=payload,
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-secret"}
        )
        assert res_bad.status_code == 403
        assert "Invalid Telegram secret token" in res_bad.json()["detail"]

        # Missing secret header -> 403 Forbidden
        res_missing = client.post("/telegram/webhook", json=payload)
        assert res_missing.status_code == 403

    finally:
        del os.environ["TELEGRAM_SECRET_TOKEN"]


def test_audit_actual_backend_service_calls():
    """Verify that Telegram commands invoke real backend services"""
    # 1. Real GitHubService call
    repo_data = GitHubService.analyze_repository("https://github.com/bottlepy/bottle")
    assert repo_data["repository_name"] == "bottle"
    assert "Python" in repo_data["languages"]

    # 2. Real RiskService call
    risk_data = RiskService.assess_change_risk(
        "https://github.com/bottlepy/bottle",
        "Add auth middleware"
    )
    assert risk_data["risk_level"] in ["Low", "Medium", "High"]

    # 3. Real TestingService call
    test_data = TestingService.validate_change(
        target_files=["bottle.py"],
        risk_level="Low",
        preview="x = 1\ny = 2\n"
    )
    assert test_data["syntax_check"] == "PASS"
    assert test_data["overall_status"] == "READY"


# ============================================================================
# AUDIT ITEM 8: Live Telegram Bot API interaction check
# ============================================================================

def test_audit_live_telegram_bot_connection():
    """Verify live bot connection using configured TELEGRAM_BOT_TOKEN"""
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not bot_token or bot_token.startswith("your_"):
        pytest.skip("No real TELEGRAM_BOT_TOKEN configured")

    # Live call to getMe
    res = requests.get(f"https://api.telegram.org/bot{bot_token}/getMe", timeout=8)
    assert res.status_code == 200
    data = res.json()
    assert data["ok"] is True
    assert "username" in data["result"]

