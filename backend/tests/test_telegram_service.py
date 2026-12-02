"""
Tests for Telegram Bot Integration
Verifies start command, keyboard, follow-ups, backend service connections,
error handling, session expiry, prevention of mock success, and webhook security.
"""

import pytest
import os
import json
from unittest.mock import patch, MagicMock
from datetime import datetime, timedelta
from fastapi.testclient import TestClient

from app.services.telegram_service import TelegramService, SESSION_TIMEOUT_MINUTES
from app.schemas.telegram import (
    TelegramUser,
    TelegramChat,
    TelegramMessage,
    TelegramUpdate,
    TelegramCommandRequest,
    TelegramCommandResponse,
    TelegramBotStatus
)
from main import app


@pytest.fixture(autouse=True)
def clean_sessions():
    """Reset Telegram service session state before each test"""
    TelegramService._user_sessions.clear()
    TelegramService._command_logs.clear()
    TelegramService._total_commands = 0
    yield
    TelegramService._user_sessions.clear()
    TelegramService._command_logs.clear()
    TelegramService._total_commands = 0


client = TestClient(app)


# ============================================================================
# 1. /start Command and Reply Keyboard
# ============================================================================

def test_start_command_returns_welcome_and_keyboard():
    """Requirement 1: Make /start display the welcome message and keyboard."""
    response = TelegramService.process_command(
        user_id=123,
        username="alice",
        command="/start",
        arguments=None
    )

    assert response["success"] is True
    assert "Welcome to TeleBot" in response["message"]
    assert "alice" in response["message"]
    assert "reply_markup" in response

    markup = response["reply_markup"]
    assert "keyboard" in markup
    assert markup["resize_keyboard"] is True

    # Validate that keyboard rows have button objects with 'text'
    keyboard = markup["keyboard"]
    button_texts = [btn["text"] for row in keyboard for btn in row]
    assert "📂 Analyze Repository" in button_texts
    assert "⚠️ Risk Analysis" in button_texts
    assert "✅ Validation" in button_texts
    assert "📊 Dashboard" in button_texts
    assert "❓ Help" in button_texts


def test_start_command_via_webhook_endpoint():
    """Requirement 1: Test /start via real TelegramUpdate webhook route"""
    payload = {
        "update_id": 1001,
        "message": {
            "message_id": 1,
            "from": {"id": 12345, "first_name": "Alice", "username": "alice"},
            "chat": {"id": 12345, "type": "private"},
            "date": 1600000000,
            "text": "/start"
        }
    }

    with patch.object(TelegramService, "send_message") as mock_send:
        mock_send.return_value = {"ok": True}
        res = client.post("/telegram/webhook", json=payload)
        assert res.status_code == 200
        assert res.json() == {"ok": True}


# ============================================================================
# 2. Repository URL Follow-up Handling
# ============================================================================

def test_repo_command_without_args_sets_follow_up():
    """Requirement 2: /repo without args prompts for URL and sets pending action"""
    res = TelegramService.process_command(
        user_id=200,
        username="bob",
        command="/repo",
        arguments=None
    )

    assert res["success"] is False
    assert "Please provide a GitHub repository URL" in res["message"]

    session = TelegramService.get_or_create_session(200)
    assert session["pending_action"] == "awaiting_repo_url"


def test_repo_follow_up_success():
    """Requirement 2: Following up with valid URL analyzes repo and clears pending action"""
    TelegramService.set_session_pending_action(200, "awaiting_repo_url")

    mock_analysis = {
        "repository_name": "bottle",
        "repository_url": "https://github.com/bottlepy/bottle",
        "languages": ["Python"],
        "frameworks": ["WSGI"],
        "dependencies_count": 0,
        "file_count": 12,
        "risk_score": 10,
        "summary": "Fast and simple microframework"
    }

    with patch("app.services.telegram_service.GitHubService.analyze_repository", return_value=mock_analysis):
        res = TelegramService.process_command(
            user_id=200,
            username="bob",
            command="https://github.com/bottlepy/bottle",
            arguments=None
        )

        assert res["success"] is True
        assert "Repository analyzed successfully" in res["message"]
        assert "bottle" in res["message"]

        session = TelegramService.get_or_create_session(200)
        assert session["active_repository"] == "https://github.com/bottlepy/bottle"
        assert session["pending_action"] is None


def test_repo_follow_up_invalid_url_keeps_state():
    """Requirement 2: Following up with invalid URL returns error and retains follow-up state"""
    TelegramService.set_session_pending_action(200, "awaiting_repo_url")

    res = TelegramService.process_command(
        user_id=200,
        username="bob",
        command="not-a-valid-url",
        arguments=None
    )

    assert res["success"] is False
    assert "Invalid repository URL" in res["message"]

    session = TelegramService.get_or_create_session(200)
    assert session["pending_action"] == "awaiting_repo_url"


def test_keyboard_analyze_repo_button_initiates_follow_up():
    """Requirement 2: Tapping '📂 Analyze Repository' initiates awaiting_repo_url"""
    res = TelegramService.process_command(
        user_id=201,
        username="charlie",
        command="📂 Analyze Repository",
        arguments=None
    )

    assert res["success"] is True
    assert "send me the GitHub repository URL" in res["message"]
    session = TelegramService.get_or_create_session(201)
    assert session["pending_action"] == "awaiting_repo_url"


# ============================================================================
# 3. Risk-Analysis Request Follow-ups
# ============================================================================

def test_risk_follow_up_when_no_repo_set():
    """Requirement 3: /risk without repo prompts for repo URL first"""
    res = TelegramService.process_command(
        user_id=300,
        username="dan",
        command="/risk",
        arguments=None
    )

    assert res["success"] is False
    assert "No active repository set" in res["message"]
    session = TelegramService.get_or_create_session(300)
    assert session["pending_action"] == "awaiting_risk_repo_url"


def test_risk_follow_up_multi_turn_flow():
    """Requirement 3: Multi-turn flow: URL provided -> transitions to awaiting change request -> assessment"""
    TelegramService.set_session_pending_action(300, "awaiting_risk_repo_url")

    # Step 1: User provides repo URL
    step1 = TelegramService.process_command(
        user_id=300,
        username="dan",
        command="https://github.com/bottlepy/bottle",
        arguments=None
    )
    assert step1["success"] is True
    assert "describe the change request" in step1["message"]
    session = TelegramService.get_or_create_session(300)
    assert session["active_repository"] == "https://github.com/bottlepy/bottle"
    assert session["pending_action"] == "awaiting_risk_change_request"

    # Step 2: User provides change request
    mock_risk = {
        "risk_level": "Low",
        "risk_score": 15,
        "affected_files_count": 1,
        "recommendation": "Proceed with standard testing",
        "reasons": ["Limited number of files affected"]
    }

    with patch("app.services.telegram_service.RiskService.assess_change_risk", return_value=mock_risk) as mock_assess:
        step2 = TelegramService.process_command(
            user_id=300,
            username="dan",
            command="Add helper utility function",
            arguments=None
        )

        assert step2["success"] is True
        assert "Risk Assessment Results" in step2["message"]
        assert "Level: Low" in step2["message"]
        assert session["pending_action"] is None
        mock_assess.assert_called_once()


# ============================================================================
# 4. Validation Request Follow-ups & Preventing Mock Success
# ============================================================================

def test_validate_follow_up_without_repo():
    """Requirement 4: /validate without active repo prompts for repo URL"""
    res = TelegramService.process_command(
        user_id=400,
        username="eva",
        command="/validate",
        arguments=None
    )

    assert res["success"] is False
    assert "No active repository" in res["message"]
    session = TelegramService.get_or_create_session(400)
    assert session["pending_action"] == "awaiting_val_repo_url"


def test_validate_prevents_mock_success_when_no_changes_and_no_files():
    """Requirement 7: Prevent mock success when no code or files exist to validate"""
    TelegramService.update_session_repository(400, "https://github.com/bottlepy/bottle")

    res = TelegramService.process_command(
        user_id=400,
        username="eva",
        command="/validate",
        arguments=None
    )

    assert res["success"] is False
    assert "No pending changes to validate" in res["message"]
    session = TelegramService.get_or_create_session(400)
    assert session["pending_action"] == "awaiting_val_target_files"


def test_validate_failure_reports_failed_status():
    """Requirement 7: Failed syntax checks report success=False, not mock PASS"""
    TelegramService.update_session_repository(400, "https://github.com/bottlepy/bottle")
    TelegramService.update_session_changes(400, {
        "risk_level": "Medium",
        "all_changes": [{"file": "bad.py", "new": "def broken_syntax(:"}],
        "files_modified": 1
    })

    res = TelegramService.process_command(
        user_id=400,
        username="eva",
        command="/validate",
        arguments=None
    )

    assert res["success"] is False
    assert "Syntax Check: FAIL" in res["message"]
    assert "❌ Code Validation Report" in res["message"]


def test_validate_success_with_valid_changes():
    """Requirement 4 & 5: Valid changes pass real TestingService validation"""
    TelegramService.update_session_repository(400, "https://github.com/bottlepy/bottle")
    TelegramService.update_session_changes(400, {
        "risk_level": "Low",
        "all_changes": [{"file": "util.py", "new": "def add(a, b):\n    return a + b\n"}],
        "files_modified": 1
    })

    res = TelegramService.process_command(
        user_id=400,
        username="eva",
        command="/validate",
        arguments=None
    )

    assert res["success"] is True
    assert "Syntax Check: PASS" in res["message"]
    assert "Validation Check: PASS" in res["message"]
    assert "READY" in res["message"]


# ============================================================================
# 5. Connection to Backend Services (Modify, Commit, Rollback)
# ============================================================================

def test_modify_command_calls_ai_service():
    """Requirement 5: /modify calls AIService to generate real modifications"""
    TelegramService.update_session_repository(500, "https://github.com/bottlepy/bottle")

    mock_analysis = {"target_files": ["app.py"], "summary": "Add route", "preview": "..."}
    mock_modification = {
        "risk_level": "Low",
        "files_modified": 1,
        "modification_summary": "Added hello route",
        "preview": {"unified_diff": "+@app.route('/hello')\ndef hello(): return 'hi'"},
        "recommendations": ["Test the route"],
        "all_changes": [{"file": "app.py", "new": "@app.route('/hello')\ndef hello(): return 'hi'\n"}]
    }

    with patch("app.services.telegram_service.AIService.analyze_modification", return_value=mock_analysis):
        with patch("app.services.telegram_service.AIService.generate_code_modification", return_value=mock_modification) as mock_gen:
            res = TelegramService.process_command(
                user_id=500,
                username="frank",
                command="/modify",
                arguments="Add hello route"
            )

            assert res["success"] is True
            assert "AI Code Modification Generated" in res["message"]
            assert "Diff Preview:" in res["message"]

            session = TelegramService.get_or_create_session(500)
            assert session["latest_changes"] == mock_modification
            mock_gen.assert_called_once()


def test_commit_command_calls_commit_service():
    """Requirement 5: /commit creates real commit via CommitService and clears latest_changes"""
    TelegramService.update_session_repository(500, "https://github.com/bottlepy/bottle")
    TelegramService.update_session_changes(500, {
        "risk_level": "Low",
        "modification_summary": "Added hello route",
        "preview": {"file": "app.py", "unified_diff": "diff..."},
        "all_changes": [{"file": "app.py", "new": "print('hello')"}]
    })

    mock_commit = {
        "commit_id": "commit_test_12345",
        "git_sha": "abcdef1234567890",
        "branch": "main",
        "message": "Added hello route",
        "pushed": False,
        "timestamp": datetime.now().isoformat(),
        "status": "COMMITTED"
    }

    with patch("app.services.telegram_service.CommitService.create_commit", return_value=mock_commit) as mock_c:
        res = TelegramService.process_command(
            user_id=500,
            username="frank",
            command="/commit",
            arguments="Added hello route"
        )

        assert res["success"] is True
        assert "Commit created successfully" in res["message"]
        assert "commit_test_12345" in res["message"]
        assert "abcdef12" in res["message"]

        session = TelegramService.get_or_create_session(500)
        assert session["latest_changes"] is None
        mock_c.assert_called_once()


def test_rollback_command_calls_commit_service():
    """Requirement 5: /rollback reverts commit via CommitService"""
    mock_rollback = {
        "rollback_commit_id": "rollback_test_99999",
        "git_sha": "9876543210abcdef",
        "original_commit_id": "commit_test_12345",
        "branch": "main",
        "message": "Reverted commit_test_12345",
        "status": "ROLLED_BACK",
        "pushed": False
    }

    with patch("app.services.telegram_service.CommitService.rollback_commit", return_value=mock_rollback) as mock_rb:
        res = TelegramService.process_command(
            user_id=500,
            username="frank",
            command="/rollback",
            arguments="commit_test_12345"
        )

        assert res["success"] is True
        assert "Rollback completed successfully" in res["message"]
        assert "rollback_test_99999" in res["message"]
        mock_rb.assert_called_once()


# ============================================================================
# 6. Invalid Inputs, Errors, Session Expiry & Cancel
# ============================================================================

def test_unknown_command_returns_help_hint():
    """Requirement 6: Unknown command returns clear error without crashing"""
    res = TelegramService.process_command(
        user_id=600,
        username="grace",
        command="/nonexistent",
        arguments=None
    )

    assert res["success"] is False
    assert "Unknown command" in res["message"]
    assert "/help" in res["message"]


def test_cancel_command_clears_pending_action():
    """Requirement 6: /cancel resets active follow-up prompt"""
    TelegramService.set_session_pending_action(600, "awaiting_repo_url")

    res = TelegramService.process_command(
        user_id=600,
        username="grace",
        command="/cancel",
        arguments=None
    )

    assert res["success"] is True
    assert "cancelled" in res["message"].lower()

    session = TelegramService.get_or_create_session(600)
    assert session["pending_action"] is None


def test_session_expiry_after_30_minutes():
    """Requirement 6: Sessions expire after 30 minutes of inactivity and are reset"""
    # Create active session with past timestamp
    session = TelegramService.get_or_create_session(600, "grace")
    session["active_repository"] = "https://github.com/bottlepy/bottle"
    session["last_activity"] = (datetime.now() - timedelta(minutes=31)).isoformat()

    # Next interaction triggers expiry reset
    res = TelegramService.process_command(
        user_id=600,
        username="grace",
        command="/status",
        arguments=None
    )

    assert "Your previous session expired due to inactivity" in res["message"]
    # Check that repo was reset
    assert "None (use /repo <url> to set)" in res["message"]


# ============================================================================
# 8. Webhook Secret Token Verification
# ============================================================================

def test_webhook_secret_token_verification():
    """Requirement 8: Protect webhook using Telegram secret-token verification"""
    secret = "my-secure-telegram-token-12345"

    with patch.dict(os.environ, {"TELEGRAM_SECRET_TOKEN": secret}):
        payload = {
            "update_id": 999,
            "message": {
                "message_id": 10,
                "from": {"id": 700, "first_name": "Heidi"},
                "chat": {"id": 700, "type": "private"},
                "date": 1600000000,
                "text": "/help"
            }
        }

        # Request with correct secret token header -> 200 OK
        with patch.object(TelegramService, "send_message") as mock_send:
            mock_send.return_value = {"ok": True}
            res_valid = client.post(
                "/telegram/webhook",
                json=payload,
                headers={"X-Telegram-Bot-Api-Secret-Token": secret}
            )
            assert res_valid.status_code == 200

        # Request with incorrect secret token header -> 403 Forbidden
        res_invalid = client.post(
            "/telegram/webhook",
            json=payload,
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong-token"}
        )
        assert res_invalid.status_code == 403
        assert "Invalid Telegram secret token" in res_invalid.json()["detail"]

        # Request without header when secret is configured -> 403 Forbidden
        res_missing = client.post(
            "/telegram/webhook",
            json=payload
        )
        assert res_missing.status_code == 403


# ============================================================================
# 9. /dashboard Command and Keyboard Button
# ============================================================================

def test_dashboard_command_without_active_repository():
    """Requirement: If no repository is active, /dashboard returns a helpful message"""
    res = TelegramService.process_command(
        user_id=801,
        username="ian",
        command="/dashboard",
        arguments=None
    )

    assert res["success"] is False
    assert "TeleBot Dashboard" in res["message"]
    assert "No repository is currently selected" in res["message"]
    assert "/repo <github_url>" in res["message"]
    assert res["data"]["active_repository"] is None


def test_dashboard_keyboard_button_without_active_repository():
    """Requirement: Keyboard button '📊 Dashboard' calls the same handler when no repo active"""
    res = TelegramService.process_command(
        user_id=802,
        username="ian",
        command="📊 Dashboard",
        arguments=None
    )

    assert res["success"] is False
    assert "TeleBot Dashboard" in res["message"]
    assert "No repository is currently selected" in res["message"]
    assert res["data"]["active_repository"] is None


def test_dashboard_command_with_active_repository():
    """Requirement: Reuses backend services to return repository status, analysis, risk and validation summaries"""
    user_id = 803
    repo_url = "https://github.com/bottlepy/bottle"
    TelegramService.update_session_repository(user_id, repo_url)

    mock_analysis = {
        "repository_name": "bottle",
        "repository_url": repo_url,
        "languages": ["Python"],
        "frameworks": ["WSGI"],
        "dependencies_count": 0,
        "file_count": 12,
        "risk_score": 10,
        "summary": "Fast and simple microframework for small web applications."
    }

    session = TelegramService.get_or_create_session(user_id)
    session["latest_analysis"] = mock_analysis
    session["latest_risk"] = {
        "risk_level": "Low",
        "risk_score": 15,
        "recommendation": "Proceed with standard testing",
        "reasons": ["Limited file impact"]
    }
    session["latest_validation"] = {
        "syntax_check": "PASS",
        "validation_check": "PASS",
        "overall_status": "READY",
        "recommendation": "Safe to proceed",
        "issues": []
    }
    session["latest_changes"] = {
        "files_modified": 1,
        "modification_summary": "Added ping endpoint"
    }

    res = TelegramService.process_command(
        user_id=user_id,
        username="ian",
        command="/dashboard",
        arguments=None
    )

    assert res["success"] is True
    assert "TeleBot Repository Dashboard" in res["message"]
    assert "Repository: bottle" in res["message"]
    assert repo_url in res["message"]
    assert "Python" in res["message"]
    assert "WSGI" in res["message"]
    assert "Fast and simple microframework" in res["message"]
    assert "Level: Low" in res["message"]
    assert "Syntax: PASS" in res["message"]
    assert "Overall Status: READY" in res["message"]
    assert "1 file(s) modified: Added ping endpoint" in res["message"]

    assert res["data"]["active_repository"] == repo_url
    assert res["data"]["repository_name"] == "bottle"
    assert res["data"]["analysis"]["repository_name"] == "bottle"
    assert res["data"]["risk"]["risk_level"] == "Low"
    assert res["data"]["validation"]["overall_status"] == "READY"
    assert res["data"]["pending_changes"]["files_modified"] == 1


def test_dashboard_keyboard_button_with_active_repository():
    """Requirement: Keyboard button '📊 Dashboard' calls handler with active repository"""
    user_id = 804
    repo_url = "https://github.com/bottlepy/bottle"
    TelegramService.update_session_repository(user_id, repo_url)

    mock_analysis = {
        "repository_name": "bottle",
        "repository_url": repo_url,
        "languages": ["Python"],
        "frameworks": ["WSGI"],
        "dependencies_count": 0,
        "file_count": 12,
        "risk_score": 10,
        "summary": "Fast and simple microframework."
    }

    session = TelegramService.get_or_create_session(user_id)
    session["latest_analysis"] = mock_analysis

    res = TelegramService.process_command(
        user_id=user_id,
        username="ian",
        command="📊 Dashboard",
        arguments=None
    )

    assert res["success"] is True
    assert "TeleBot Repository Dashboard" in res["message"]
    assert "Repository: bottle" in res["message"]
    assert res["data"]["active_repository"] == repo_url


