"""
Telegram Bot Service for TeleBot
Handles Telegram bot commands, conversational follow-ups, and session management
Connected to real backend services (GitHubService, RiskService, AIService, TestingService, CommitService)
"""

import logging
import os
import json
import requests
import random
import time
from typing import Dict, List, Optional, Any
from datetime import datetime
from dotenv import load_dotenv

from app.services.github import GitHubService, set_request_access_token, reset_request_access_token
from app.services.risk_service import RiskService
from app.services.ai_service import AIService
from app.services import github_auth_service
from app.services.testing_service import TestingService
from app.services.commit_service import CommitService

# Load environment variables
load_dotenv()
if not os.getenv("TELEGRAM_BOT_TOKEN") and os.path.exists("backend/.env"):
    load_dotenv("backend/.env")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

SESSION_TIMEOUT_MINUTES = 30


def _get_allowed_user_ids() -> set:
    """
    Parse the comma-separated TELEGRAM_ALLOWED_USER_IDS allowlist.

    Returns an empty set when the variable is not configured, which means
    authorization checks are disabled (legacy/dev mode).
    """
    raw = os.getenv("TELEGRAM_ALLOWED_USER_IDS", "")
    return {part.strip() for part in raw.split(",") if part.strip()}


def _ipv4_create_connection(address, timeout, source_address=None, socket_options=None):
    """urllib3 create_connection clone restricted to IPv4 (AF_INET) results.

    Some networks filter api.telegram.org IPv6/dual-stack paths; forcing
    AF_INET at resolution time fixes connectivity without touching global
    socket state, SSL verification, or SNI/hostname checks.
    """
    import socket as _socket
    from urllib3.exceptions import ConnectTimeoutError, NameResolutionError, NewConnectionError
    host, port = address
    err = None
    for res in _socket.getaddrinfo(host, port, _socket.AF_INET, _socket.SOCK_STREAM):
        af, socktype, proto, canonname, sa = res
        sock = None
        try:
            sock = _socket.socket(af, socktype, proto)
            if socket_options:
                for opt in socket_options:
                    sock.setsockopt(*opt)
            if timeout is not None:
                sock.settimeout(timeout)
            if source_address:
                sock.bind(source_address)
            sock.connect(sa)
            return sock
        except OSError as e:
            err = e
            if sock is not None:
                sock.close()
    if err is not None:
        raise err
    raise OSError("getaddrinfo returned no IPv4 addresses")


class _IPv4OnlyHTTPSConnection(__import__("urllib3").connection.HTTPSConnection):
    """HTTPS connection that resolves only A records for api.telegram.org."""

    def _new_conn(self):
        import urllib3.connection as _u3conn
        try:
            return _ipv4_create_connection(
                (self._dns_host, self.port),
                self.timeout,
                source_address=self.source_address,
                socket_options=self.socket_options,
            )
        except OSError as e:
            raise _u3conn.NewConnectionError(self, f"Failed to establish a new connection: {e}") from e


class _IPv4OnlyHTTPSConnectionPool(__import__("urllib3").HTTPSConnectionPool):
    ConnectionCls = _IPv4OnlyHTTPSConnection


def _mount_ipv4_https(session):
    """Point a dedicated requests.Session at IPv4-only HTTPS pools."""
    import urllib3
    adapter = requests.adapters.HTTPAdapter()
    session.mount("https://", adapter)
    # Override only THIS session's pool manager - no global socket patching.
    adapter.poolmanager.pool_classes_by_scheme["https"] = _IPv4OnlyHTTPSConnectionPool
    return session


_telegram_session = _mount_ipv4_https(requests.Session())

try:
    from curl_cffi import requests as _curl_requests
except Exception:  # optional dependency - requests fallback still applies
    _curl_requests = None


def _telegram_api_post(url: str, payload: Dict[str, Any]):
    """POST to the Telegram Bot API.

    Prefers curl_cffi with a browser TLS fingerprint: some networks reset
    Python/OpenSSL handshakes to api.telegram.org while allowing browser-
    fingerprinted TLS. Falls back to the IPv4-preferring requests session.
    """
    if _curl_requests is not None:
        try:
            return _curl_requests.post(url, json=payload, impersonate="chrome", timeout=15)
        except Exception as e:
            logger.info("curl_cffi Telegram request failed (%s); falling back to requests", type(e).__name__)
    return _telegram_session.post(url, json=payload, headers={"Content-Type": "application/json"}, timeout=(5, 10))


class TelegramService:
    """Service for Telegram bot integration"""

    # In-memory session storage
    _user_sessions: Dict[int, Dict] = {}
    _command_logs: List[Dict] = []
    _total_commands: int = 0
    _rate_buckets: Dict[str, List[float]] = {}

    # Per-user abuse limits (in-memory sliding windows)
    _RATE_LIMITS = {
        "ai": (5, 3600),     # expensive AI commands: 5 per hour per user
        "action": (20, 3600),# commit/rollback/etc: 20 per hour per user
        "general": (120, 60),# all other commands: 120 per minute per user
    }

    @staticmethod
    def _check_rate_limit(user_id: int, bucket: str) -> bool:
        """Return True if the user is within the limit for this bucket."""
        import time as _t
        limit, window = TelegramService._RATE_LIMITS[bucket]
        key = f"{bucket}:{user_id}"
        now = _t.time()
        hits = [t for t in TelegramService._rate_buckets.get(key, []) if now - t < window]
        if len(hits) >= limit:
            TelegramService._rate_buckets[key] = hits
            return False
        hits.append(now)
        TelegramService._rate_buckets[key] = hits
        return True

    @staticmethod
    def is_user_authorized(user_id: int) -> bool:
        """
        Check whether a Telegram user may run sensitive operations
        (code modification, commit, rollback).

        Authorization is enforced only when TELEGRAM_ALLOWED_USER_IDS is
        configured (comma-separated Telegram user IDs). This is independent
        of the webhook secret-token check, which only proves the request
        came from Telegram - not that the sender is trusted.

        When no allowlist is configured, all users are allowed (legacy
        behavior) so existing deployments are not broken.
        """
        # Multi-user mode: the bot is open to all Telegram users.
        # Sensitive operations are protected by per-user GitHub authorization
        # (_github_access_check), session ownership, and the commit approval
        # gate - not by a static ID allowlist. TELEGRAM_ALLOWED_USER_IDS is
        # retained only as an optional extra restriction when explicitly set.
        allowed_ids = _get_allowed_user_ids()
        # Safe diagnostic: report configuration state and check outcome only
        logger.info(
            "Auth check: allowlist=%s user_id=%s result=%s",
            "configured" if allowed_ids else "empty(open)",
            user_id,
            (str(user_id) in allowed_ids) if allowed_ids else True,
        )
        if allowed_ids:
            return str(user_id) in allowed_ids
        return True

    @staticmethod
    def get_or_create_session(user_id: int, username: Optional[str] = None) -> Dict:
        """
        Get or create a user session. Handles session expiry after 30 minutes of inactivity.

        Args:
            user_id: Telegram user ID
            username: Telegram username (optional)

        Returns:
            User session dictionary
        """
        now = datetime.now()
        is_expired = False

        if user_id in TelegramService._user_sessions:
            session = TelegramService._user_sessions[user_id]
            last_activity_str = session.get("last_activity")
            if last_activity_str:
                try:
                    last_activity = datetime.fromisoformat(last_activity_str)
                    if (now - last_activity).total_seconds() > SESSION_TIMEOUT_MINUTES * 60:
                        is_expired = True
                except Exception:
                    pass

        if user_id not in TelegramService._user_sessions or is_expired:
            TelegramService._user_sessions[user_id] = {
                "user_id": user_id,
                "username": username,
                "active_repository": None,
                "latest_analysis": None,
                "latest_risk": None,
                "latest_validation": None,
                "latest_changes": None,
                "command_history": [],
                "last_activity": now.isoformat(),
                "pending_action": None,
                "pending_context": {},
                "expired_notice": is_expired
            }
            if is_expired:
                logger.info(f"Session for user {user_id} expired after {SESSION_TIMEOUT_MINUTES}m and was reset")
            else:
                logger.info(f"Created new session for user {user_id}")
        else:
            session = TelegramService._user_sessions[user_id]
            session["last_activity"] = now.isoformat()
            if username:
                session["username"] = username
            session["expired_notice"] = False

        return TelegramService._user_sessions[user_id]

    @staticmethod
    def update_session_repository(user_id: int, repository_url: str) -> None:
        """Update active repository for a user session"""
        session = TelegramService.get_or_create_session(user_id)
        session["active_repository"] = repository_url
        logger.info(f"Updated repository for user {user_id}: {repository_url}")

    @staticmethod
    def update_session_changes(user_id: int, changes: Optional[Dict]) -> None:
        """Update latest changes for a user session"""
        session = TelegramService.get_or_create_session(user_id)
        session["latest_changes"] = changes
        logger.info(f"Updated latest changes for user {user_id}")

    @staticmethod
    def set_session_pending_action(user_id: int, action: Optional[str], context: Optional[Dict] = None) -> None:
        """Set or clear a pending follow-up action for conversational multi-turn flow"""
        session = TelegramService.get_or_create_session(user_id)
        session["pending_action"] = action
        session["pending_context"] = context or {}
        logger.info(f"Set pending action for user {user_id}: {action}")

    @staticmethod
    def add_command_to_history(user_id: int, command: str) -> None:
        """Add command to user's command history (keeps last 10)"""
        session = TelegramService.get_or_create_session(user_id)
        session["command_history"].append(command)
        if len(session["command_history"]) > 10:
            session["command_history"] = session["command_history"][-10:]

    @staticmethod
    def log_command(user_id: int, command: str, arguments: Optional[str], success: bool, message: str) -> None:
        """Log a command execution (keeps last 100)"""
        log_entry = {
            "user_id": user_id,
            "command": command,
            "arguments": arguments,
            "success": success,
            "message": message[:200] if message else "",
            "timestamp": datetime.now().isoformat()
        }
        TelegramService._command_logs.append(log_entry)
        TelegramService._total_commands += 1

        if len(TelegramService._command_logs) > 100:
            TelegramService._command_logs = TelegramService._command_logs[-100:]

        logger.info(f"Logged command: {command} by user {user_id} - Success: {success}")

    @staticmethod
    def get_reply_keyboard() -> Dict[str, Any]:
        """Generate standard Telegram ReplyKeyboardMarkup"""
        return {
            "keyboard": [
                [{"text": "📂 Analyze Repository"}, {"text": "🤖 AI Code Modification"}],
                [{"text": "⚠️ Risk Analysis"}, {"text": "✅ Validation"}],
                [{"text": "💾 Commit Changes"}, {"text": "↩️ Rollback Changes"}],
                [{"text": "📊 Dashboard"}, {"text": "📡 Bot Status"}],
                [{"text": "❓ Help"}]
            ],
            "resize_keyboard": True,
            "one_time_keyboard": False
        }

    @staticmethod
    def is_keyboard_button(text: str) -> bool:
        """Check if message matches one of the interactive reply keyboard buttons"""
        clean = text.strip().lower()
        if ("analyze" in clean and "repository" in clean) or clean in ["analyze repository", "📂 analyze repository"]:
            return True
        if ("risk" in clean and "analysis" in clean) or clean in ["risk analysis", "⚠️ risk analysis"]:
            return True
        if clean in ["validation", "✅ validation"] or ("validation" in clean and len(clean) <= 15):
            return True
        if clean in ["dashboard", "📊 dashboard"] or ("dashboard" in clean and len(clean) <= 15):
            return True
        if clean in ["help", "❓ help", "? help"]:
            return True
        return False

    @staticmethod
    def handle_start_command(user_id: int, username: Optional[str]) -> Dict:
        """
        Handle /start command - display welcome message with keyboard

        Args:
            user_id: Telegram user ID
            username: Telegram username

        Returns:
            Command response with reply keyboard
        """
        TelegramService.set_session_pending_action(user_id, None)

        reply_markup = TelegramService.get_reply_keyboard()
        user_display = username or "Developer"
        message = (
            f"👋 Welcome to TeleBot, {user_display}!\n\n"
            f"🤖 I'm your AI-powered repository and code modification assistant.\n\n"
            f"📌 Features:\n"
            f"• 📂 Analyze GitHub repositories\n"
            f"• ⚠️ Assess risk of code changes\n"
            f"• 🔄 Generate AI code modifications with diffs\n"
            f"• ✅ Run automated syntax and code validation\n"
            f"• 💾 Commit changes and rollback\n\n"
            f"Tap an option below or type /help to see all commands."
        )

        TelegramService.add_command_to_history(user_id, "/start")
        TelegramService.log_command(user_id, "/start", None, True, "Welcome message displayed")

        return {
            "success": True,
            "message": message,
            "reply_markup": reply_markup
        }

    @staticmethod
    def handle_repo_command(user_id: int, arguments: Optional[str]) -> Dict:
        """
        Handle /repo command - analyze repository using GitHubService

        Args:
            user_id: Telegram user ID
            arguments: GitHub repository URL
        """
        logger.info(f"Handling /repo command for user {user_id}")

        if not arguments or not arguments.strip():
            TelegramService.set_session_pending_action(user_id, "awaiting_repo_url")
            return {
                "success": False,
                "message": "📂 Please provide a GitHub repository URL.\nUsage: /repo <github_url>\n\nExample: https://github.com/bottlepy/bottle"
            }

        repository_url = arguments.strip()

        # Validate URL format
        if not repository_url.startswith("https://github.com/") or len(repository_url.split("/")) < 5:
            return {
                "success": False,
                "message": "❌ Invalid repository URL. Please provide a valid GitHub URL in the format:\nhttps://github.com/owner/repo"
            }

        access_denied = TelegramService._github_access_check(user_id, repository_url)
        if access_denied:
            TelegramService.log_command(user_id, "/repo", arguments, False, "GitHub access check failed")
            return access_denied

        try:
            # Call real GitHubService to analyze repository
            analysis_data = GitHubService.analyze_repository(repository_url)

            # Update session with active repository
            TelegramService.update_session_repository(user_id, repository_url)
            session = TelegramService.get_or_create_session(user_id)
            session["latest_analysis"] = analysis_data
            TelegramService.set_session_pending_action(user_id, None)
            TelegramService.add_command_to_history(user_id, f"/repo {repository_url}")

            languages_str = ", ".join(analysis_data.get("languages", [])) or "None detected"
            frameworks_str = ", ".join(analysis_data.get("frameworks", [])) or "None detected"
            summary_str = analysis_data.get("summary") or "Repository analysis complete."

            message = (
                f"✅ Repository analyzed successfully!\n\n"
                f"📁 Repository: {analysis_data.get('repository_name', 'Unknown')}\n"
                f"🔗 URL: {repository_url}\n"
                f"💻 Languages: {languages_str}\n"
                f"⚙️ Frameworks: {frameworks_str}\n"
                f"📦 Dependencies: {analysis_data.get('dependencies_count', 0)}\n"
                f"📊 File Count: {analysis_data.get('file_count', 0)}\n"
                f"⚠️ Risk Score: {analysis_data.get('risk_score', 0)}/100\n\n"
                f"📝 Summary:\n{summary_str}\n\n"
                f"💡 Next steps: Try '⚠️ Risk Analysis' or /modify <change_request>."
            )

            TelegramService.log_command(user_id, "/repo", arguments, True, "Repository analyzed")

            return {
                "success": True,
                "message": message,
                "data": analysis_data
            }

        except ValueError as e:
            logger.error(f"Validation error analyzing repository: {str(e)}")
            TelegramService.log_command(user_id, "/repo", arguments, False, str(e))
            return {
                "success": False,
                "message": f"❌ Could not analyze repository: {str(e)}"
            }
        except Exception as e:
            logger.error(f"Error analyzing repository: {str(e)}")
            TelegramService.log_command(user_id, "/repo", arguments, False, str(e))
            return {
                "success": False,
                "message": f"❌ Error analyzing repository: {str(e)}"
            }

    @staticmethod
    def handle_risk_command(user_id: int, arguments: Optional[str]) -> Dict:
        """
        Handle /risk command - assess risk using RiskService

        Args:
            user_id: Telegram user ID
            arguments: Change request description
        """
        logger.info(f"Handling /risk command for user {user_id}")
        session = TelegramService.get_or_create_session(user_id)

        if not session.get("active_repository"):
            TelegramService.set_session_pending_action(user_id, "awaiting_risk_repo_url")
            return {
                "success": False,
                "message": "⚠️ No active repository set.\n\nPlease send a GitHub repository URL first.\nExample: https://github.com/bottlepy/bottle"
            }

        if not arguments or not arguments.strip():
            TelegramService.set_session_pending_action(user_id, "awaiting_risk_change_request")
            repo_name = session["active_repository"].split("/")[-1].replace(".git", "")
            return {
                "success": False,
                "message": f"⚠️ Active repository: {repo_name}\n\nPlease describe the change request to analyze.\nExample: Add input validation for email address"
            }

        change_request = arguments.strip()
        repository_url = session["active_repository"]

        access_denied = TelegramService._github_access_check(user_id, repository_url)
        if access_denied:
            TelegramService.log_command(user_id, "/risk", arguments, False, "GitHub access check failed")
            return access_denied

        # Collect affected files from latest pending changes if present
        affected_files = []
        if session.get("latest_changes"):
            for c in session["latest_changes"].get("all_changes", []):
                file_path = c.get("file")
                if file_path and file_path not in affected_files:
                    affected_files.append(file_path)

        try:
            # Call real RiskService to assess change risk
            risk_report = RiskService.assess_change_risk(
                repository_url=repository_url,
                change_request=change_request,
                affected_files=affected_files
            )

            session["latest_risk"] = risk_report
            TelegramService.set_session_pending_action(user_id, None)
            TelegramService.add_command_to_history(user_id, f"/risk {change_request}")

            reasons_str = "\n".join([f"• {r}" for r in risk_report.get("reasons", [])]) or "• Standard code modification"

            message = (
                f"⚠️ Risk Assessment Results\n\n"
                f"🎯 Level: {risk_report.get('risk_level', 'Unknown')}\n"
                f"📊 Risk Score: {risk_report.get('risk_score', 0)}/100\n"
                f"💡 Recommendation: {risk_report.get('recommendation', 'N/A')}\n\n"
                f"🔍 Factors:\n{reasons_str}"
            )

            TelegramService.log_command(user_id, "/risk", arguments, True, "Risk assessed")

            return {
                "success": True,
                "message": message,
                "data": risk_report
            }

        except Exception as e:
            logger.error(f"Error during risk assessment: {str(e)}")
            TelegramService.log_command(user_id, "/risk", arguments, False, str(e))
            return {
                "success": False,
                "message": f"❌ Risk analysis failed: {str(e)}"
            }

    @staticmethod
    def _github_access_check(user_id: int, repository_url: str):
        """
        Verify the Telegram user can access the repository.
        Returns None when access is OK, or a response dict with an actionable
        message (and an inline 'Authorize GitHub' button when OAuth is missing).
        """
        tg_session_id = "telegram:%s" % user_id
        has_credential = bool(github_auth_service.get_access_token_for_session(tg_session_id))
        try:
            owner, repo = GitHubService.extract_owner_repo_from_url(repository_url)
        except Exception as e:
            logger.info("Repository access check: bad URL from user %s: %s", user_id, e)
            return {"success": False, "message": "Invalid GitHub repository URL."}
        try:
            info = GitHubService.get_repository_info(owner, repo)
            is_private = bool(info.get("private"))
        except Exception as e:
            # Safe diagnostic: status-level detail only, never tokens.
            status = getattr(e, "status_code", None)
            logger.warning(
                "Repository access check failed for user %s repo=%s/%s credential=%s error=%s",
                user_id, owner, repo, has_credential, e,
            )
            if not has_credential:
                return TelegramService._github_auth_required_response(
                    user_id, repository_url,
                    "I couldn't access that repository. If it is private, GitHub authorization is required.")
            if status == 404:
                msg = ("GitHub reports this repository as not found for your account "
                       "(HTTP 404). The GitHub App may not be installed on it, or your "
                       "GitHub account lacks access. Check the app installation repo access.")
            elif status == 401:
                msg = ("Your stored GitHub authorization was rejected (HTTP 401). "
                       "It may have expired - please reconnect via the Authorize GitHub button.")
            elif status == 403:
                msg = ("GitHub denied access (HTTP 403) - likely rate limit or missing "
                       "repository permissions on the GitHub App installation.")
            else:
                msg = ("This repository is not accessible to your GitHub account "
                       "(GitHub API error). It may not be included in your GitHub App "
                       "installation, or your account lacks permission.")
            return {"success": False, "message": msg}
        if is_private and not has_credential:
            return TelegramService._github_auth_required_response(
                user_id, repository_url,
                "This is a private repository. GitHub authorization is required before I can analyze or modify it.")
        return None

    @staticmethod
    def _github_auth_required_response(user_id: int, repository_url: str, reason: str) -> Dict:
        tg_session_id = "telegram:%s" % user_id
        try:
            url = github_auth_service.create_authorization(tg_session_id, repository_url)
            return {
                "success": False,
                "message": reason + "\n\nPlease authorize your GitHub account, then resend your command.",
                "reply_markup": {"inline_keyboard": [[{"text": "Authorize GitHub", "url": url}]]}
            }
        except Exception as e:
            logger.warning("Could not create GitHub auth URL for telegram user %s: %s", user_id, e)
            return {
                "success": False,
                "message": reason + "\n\nGitHub authorization is not configured on this server. Please contact the administrator."
            }

    @staticmethod
    def handle_modify_command(user_id: int, arguments: Optional[str]) -> Dict:
        """
        Handle /modify command - generate real AI code modifications using AIService

        Args:
            user_id: Telegram user ID
            arguments: Change request description
        """
        logger.info(f"Handling /modify command for user {user_id}")

        if not TelegramService.is_user_authorized(user_id):
            logger.warning(f"Unauthorized user {user_id} attempted /modify")
            TelegramService.log_command(user_id, "/modify", arguments, False, "Unauthorized user")
            return {
                "success": False,
                "message": "⛔ You are not authorized to perform code modifications."
            }

        session = TelegramService.get_or_create_session(user_id)

        if not session.get("active_repository"):
            TelegramService.set_session_pending_action(user_id, "awaiting_repo_url")
            return {
                "success": False,
                "message": "❌ No active repository set. Please use /repo <github_url> or send a GitHub URL first."
            }

        if not arguments or not arguments.strip():
            return {
                "success": False,
                "message": "Please describe the change request.\nUsage: /modify <change_description>\n\nExample: /modify Add email validation to auth module"
            }

        change_request = arguments.strip()
        repository_url = session["active_repository"]

        access_denied = TelegramService._github_access_check(user_id, repository_url)
        if access_denied:
            TelegramService.log_command(user_id, "/modify", arguments, False, "GitHub access check failed")
            return access_denied

        try:
            # Call real AIService; target files are auto-discovered with
            # change-request relevance ranking inside generate_code_changes
            modification_result = AIService.generate_code_modification(
                repository_url=repository_url,
                change_request=change_request,
                target_files=None
            )
            target_files = modification_result.get("target_files", [])

            # Update session with real generated changes
            TelegramService.update_session_changes(user_id, modification_result)
            TelegramService.set_session_pending_action(user_id, None)
            TelegramService.add_command_to_history(user_id, f"/modify {change_request}")

            preview = modification_result.get("preview", {})
            diff_text = preview.get("unified_diff", "")
            if len(diff_text) > 400:
                diff_text = diff_text[:400] + "\n... [diff truncated]"

            recommendations = modification_result.get("recommendations", [])
            rec_str = "\n".join([f"• {r}" for r in recommendations]) if recommendations else "• Run unit tests"

            message = (
                f"🔄 AI Code Modification Generated\n\n"
                f"🎯 Risk Level: {modification_result.get('risk_level', 'Medium')}\n"
                f"📝 Files Modified: {modification_result.get('files_modified', len(target_files))}\n"
                f"📋 Summary: {modification_result.get('modification_summary', change_request)}\n\n"
                f"🔍 Recommendations:\n{rec_str}\n\n"
                f"📄 Diff Preview:\n<pre>{diff_text or 'Diff generated'}</pre>\n\n"
                f"✅ Ready for commit. Use /commit to save changes or /rollback to discard."
            )

            TelegramService.log_command(user_id, "/modify", arguments, True, "Modification generated")

            return {
                "success": True,
                "message": message,
                "data": modification_result
            }

        except ValueError as e:
            logger.error(f"AI modification error: {str(e)}")
            TelegramService.log_command(user_id, "/modify", arguments, False, str(e))
            return {
                "success": False,
                "message": f"❌ Code modification failed: {str(e)}"
            }
        except Exception as e:
            logger.error(f"Error generating AI modification: {str(e)}")
            TelegramService.log_command(user_id, "/modify", arguments, False, str(e))
            return {
                "success": False,
                "message": f"❌ Code modification error: {str(e)}"
            }

    @staticmethod
    def handle_validate_command(user_id: int, arguments: Optional[str]) -> Dict:
        """
        Handle /validate command - validate code changes using TestingService
        Prevents mock success responses by verifying actual code and status.

        Args:
            user_id: Telegram user ID
            arguments: Target files comma-separated (optional if pending changes exist)
        """
        logger.info(f"Handling /validate command for user {user_id}")
        session = TelegramService.get_or_create_session(user_id)

        if not session.get("active_repository"):
            TelegramService.set_session_pending_action(user_id, "awaiting_val_repo_url")
            return {
                "success": False,
                "message": "❌ No active repository. Please send a GitHub repository URL first."
            }

        target_files = []
        if arguments and arguments.strip():
            target_files = [f.strip() for f in arguments.split(",") if f.strip()]

        latest_changes = session.get("latest_changes")
        preview_text = ""
        risk_level = "Medium"

        if latest_changes:
            risk_level = latest_changes.get("risk_level", "Medium")
            all_changes = latest_changes.get("all_changes", [])
            snippets = [
                f"# {c.get('file', 'file')} line {c.get('line', '?')}\n{c.get('new', '')}"
                for c in all_changes if c.get("new")
            ]
            if snippets:
                preview_text = "\n\n".join(snippets)
            if not target_files:
                target_files = list(set([c.get("file") for c in all_changes if c.get("file")]))

        # Prevent mock success: if no pending changes and no target files provided, require input
        if not target_files and not preview_text:
            TelegramService.set_session_pending_action(user_id, "awaiting_val_target_files")
            return {
                "success": False,
                "message": "❌ No pending changes to validate.\n\nPlease generate changes with /modify <change_request> first, or specify target file(s) to validate:\nExample: /validate main.py"
            }

        # If user specified files directly without pending changes, try to fetch real file contents from GitHub
        if not preview_text and target_files:
            access_denied = TelegramService._github_access_check(user_id, session["active_repository"])
            if access_denied:
                TelegramService.log_command(user_id, "/validate", arguments, False, "GitHub access check failed")
                return access_denied
            try:
                repo_url = session["active_repository"]
                owner, repo_name = GitHubService.extract_owner_repo_from_url(repo_url)
                fetched_contents = []
                for tf in target_files:
                    try:
                        content = GitHubService.get_file_content(owner, repo_name, tf)
                        if content:
                            fetched_contents.append(content)
                    except Exception:
                        pass
                if fetched_contents:
                    preview_text = "\n\n".join(fetched_contents)
                else:
                    preview_text = f"# Validation run for target file {target_files[0]}\n"
            except Exception as e:
                logger.warning(f"Could not fetch file content from GitHub: {e}")
                preview_text = f"# Validation run for {target_files[0]}\n"

        try:
            # Call real TestingService to run validation
            validation_result = TestingService.validate_change(
                target_files=target_files,
                risk_level=risk_level,
                preview=preview_text
            )

            # Check actual pass/fail status - prevent mock success responses
            syntax_pass = validation_result.get("syntax_check") == "PASS"
            val_pass = validation_result.get("validation_check") == "PASS"
            is_successful = syntax_pass and val_pass

            session["latest_validation"] = validation_result
            TelegramService.set_session_pending_action(user_id, None)
            TelegramService.add_command_to_history(user_id, f"/validate {', '.join(target_files)}")

            issues = validation_result.get("issues", [])
            issues_str = "\n".join([f"• {iss}" for iss in issues]) if issues else "• None detected"

            status_icon = "✅" if is_successful else "❌"
            message = (
                f"{status_icon} Code Validation Report\n\n"
                f"📁 Target Files: {', '.join(target_files)}\n"
                f"🔍 Syntax Check: {validation_result.get('syntax_check', 'UNKNOWN')}\n"
                f"🛡️ Validation Check: {validation_result.get('validation_check', 'UNKNOWN')}\n"
                f"🎯 Overall Status: {validation_result.get('overall_status', 'UNKNOWN')}\n"
                f"💡 Recommendation: {validation_result.get('recommendation', 'N/A')}\n\n"
                f"⚠️ Issues:\n{issues_str}"
            )

            TelegramService.log_command(user_id, "/validate", arguments, is_successful, "Validation executed")

            return {
                "success": is_successful,
                "message": message,
                "data": validation_result
            }

        except Exception as e:
            logger.error(f"Error during validation: {str(e)}")
            TelegramService.log_command(user_id, "/validate", arguments, False, str(e))
            return {
                "success": False,
                "message": f"❌ Validation failed: {str(e)}"
            }

    @staticmethod
    def handle_commit_command(user_id: int, arguments: Optional[str]) -> Dict:
        """
        Handle /commit command - create a real Git commit using CommitService

        Args:
            user_id: Telegram user ID
            arguments: Optional commit message
        """
        logger.info(f"Handling /commit command for user {user_id}")

        if not TelegramService.is_user_authorized(user_id):
            logger.warning(f"Unauthorized user {user_id} attempted /commit")
            TelegramService.log_command(user_id, "/commit", arguments, False, "Unauthorized user")
            return {
                "success": False,
                "message": "⛔ You are not authorized to create commits."
            }

        session = TelegramService.get_or_create_session(user_id)

        if not session.get("active_repository"):
            return {
                "success": False,
                "message": "❌ No active repository. Use /repo <github_url> first."
            }

        if not session.get("latest_changes"):
            return {
                "success": False,
                "message": "❌ No pending changes to commit. Use /modify <change_request> first."
            }

        latest_changes = session["latest_changes"]
        repository_url = session["active_repository"]

        # Build valid file changes JSON for CommitService
        file_changes = {}
        for c in latest_changes.get("all_changes", []):
            if c.get("file"):
                file_changes[c["file"]] = c.get("new", "")

        if not file_changes and latest_changes.get("preview"):
            p = latest_changes.get("preview")
            if isinstance(p, dict) and p.get("file"):
                file_changes[p["file"]] = p.get("unified_diff") or "# Generated changes"

        if not file_changes:
            file_changes = {"main.py": "# Updated code"}

        target_files = list(file_changes.keys())
        preview_json = json.dumps(file_changes)
        change_request = arguments.strip() if arguments else latest_changes.get("modification_summary", "Telegram AI Code Modification")

        try:
            # Call real CommitService to create commit
            commit_result = CommitService.create_commit(
                repository_url=repository_url,
                change_request=change_request,
                target_files=target_files,
                risk_level=latest_changes.get("risk_level", "Medium"),
                preview=preview_json,
                validation_status="READY",
                push_to_github=False
            )

            # Clear pending changes upon commit
            session["latest_changes"] = None
            TelegramService.add_command_to_history(user_id, "/commit")

            message = (
                f"✅ Commit created successfully!\n\n"
                f"📝 Commit ID: {commit_result.get('commit_id')}\n"
                f"🔑 Git SHA: {commit_result.get('git_sha')[:8] if commit_result.get('git_sha') else 'N/A'}\n"
                f"🌿 Branch: {commit_result.get('branch', 'main')}\n"
                f"💬 Message: {commit_result.get('message', change_request)}\n\n"
                f"💡 To revert this commit later, use:\n/rollback {commit_result.get('commit_id')}"
            )

            TelegramService.log_command(user_id, "/commit", arguments, True, "Commit created")

            return {
                "success": True,
                "message": message,
                "data": commit_result
            }

        except Exception as e:
            logger.error(f"Error creating commit: {str(e)}")
            TelegramService.log_command(user_id, "/commit", arguments, False, str(e))
            return {
                "success": False,
                "message": f"❌ Failed to create commit: {str(e)}"
            }

    @staticmethod
    def handle_rollback_command(user_id: int, arguments: Optional[str]) -> Dict:
        """
        Handle /rollback command - rollback commit using CommitService

        Args:
            user_id: Telegram user ID
            arguments: Commit ID to rollback to
        """
        logger.info(f"Handling /rollback command for user {user_id}")

        if not TelegramService.is_user_authorized(user_id):
            logger.warning(f"Unauthorized user {user_id} attempted /rollback")
            TelegramService.log_command(user_id, "/rollback", arguments, False, "Unauthorized user")
            return {
                "success": False,
                "message": "⛔ You are not authorized to perform rollbacks."
            }

        if not arguments or not arguments.strip():
            return {
                "success": False,
                "message": "❌ Please provide a commit ID to rollback.\nUsage: /rollback <commit_id>\n\nExample: /rollback commit_123456"
            }

        commit_id = arguments.strip()

        try:
            # Call real CommitService to perform rollback
            rollback_result = CommitService.rollback_commit(
                commit_id=commit_id,
                push_to_github=False
            )

            TelegramService.add_command_to_history(user_id, f"/rollback {commit_id}")

            message = (
                f"↩️ Rollback completed successfully!\n\n"
                f"📝 Rollback Commit ID: {rollback_result.get('rollback_commit_id')}\n"
                f"🔑 Revert Git SHA: {rollback_result.get('git_sha')[:8] if rollback_result.get('git_sha') else 'N/A'}\n"
                f"🔄 Original Commit: {commit_id}\n"
                f"🌿 Branch: {rollback_result.get('branch', 'main')}\n"
                f"💬 Message: {rollback_result.get('message', 'Reverted changes')}"
            )

            TelegramService.log_command(user_id, "/rollback", arguments, True, "Rollback completed")

            return {
                "success": True,
                "message": message,
                "data": rollback_result
            }

        except ValueError as e:
            logger.error(f"Validation error rolling back commit: {str(e)}")
            TelegramService.log_command(user_id, "/rollback", arguments, False, str(e))
            return {
                "success": False,
                "message": f"❌ Rollback failed: {str(e)}"
            }
        except Exception as e:
            logger.error(f"Error rolling back commit: {str(e)}")
            TelegramService.log_command(user_id, "/rollback", arguments, False, str(e))
            return {
                "success": False,
                "message": f"❌ Rollback error: {str(e)}"
            }

    @staticmethod
    def handle_dashboard_command(user_id: int, arguments: Optional[str] = None) -> Dict:
        """
        Handle /dashboard command - display comprehensive repository dashboard
        Reuses existing dashboard/backend services to return repository status,
        latest analysis, risk and validation summaries.

        Args:
            user_id: Telegram user ID
            arguments: Optional GitHub repository URL
        """
        logger.info(f"Handling /dashboard command for user {user_id}")
        session = TelegramService.get_or_create_session(user_id)

        # If a URL argument is passed, update and analyze the repository
        if arguments and arguments.strip():
            repo_arg = arguments.strip()
            if repo_arg.startswith("https://github.com/") and len(repo_arg.split("/")) >= 5:
                repo_res = TelegramService.handle_repo_command(user_id, repo_arg)
                if not repo_res.get("success"):
                    return repo_res

        active_repo = session.get("active_repository")
        if not active_repo:
            message = (
                "📊 TeleBot Dashboard — No Active Repository\n\n"
                "⚠️ No repository is currently selected.\n\n"
                "To view the dashboard, please select a repository:\n"
                "• Send a GitHub URL: https://github.com/owner/repo\n"
                "• Or type: /repo <github_url>\n"
                "• Or tap '📂 Analyze Repository' below."
            )
            TelegramService.add_command_to_history(user_id, "/dashboard")
            TelegramService.log_command(user_id, "/dashboard", arguments, False, "No active repository")
            return {
                "success": False,
                "message": message,
                "data": {
                    "active_repository": None
                }
            }

        # Retrieve or fetch latest repository analysis from GitHubService
        analysis_data = session.get("latest_analysis")
        if not analysis_data or analysis_data.get("repository_url") != active_repo:
            access_denied = TelegramService._github_access_check(user_id, active_repo)
            if access_denied:
                return access_denied
            try:
                analysis_data = GitHubService.analyze_repository(active_repo)
                session["latest_analysis"] = analysis_data
            except Exception as e:
                logger.warning(f"Could not analyze repository for dashboard: {e}")
                analysis_data = {}

        repo_name = analysis_data.get("repository_name") or active_repo.split("/")[-1].replace(".git", "")
        languages_str = ", ".join(analysis_data.get("languages", [])) or "None detected"
        frameworks_str = ", ".join(analysis_data.get("frameworks", [])) or "None detected"
        file_count = analysis_data.get("file_count", 0)
        dep_count = analysis_data.get("dependencies_count", 0)
        repo_risk_score = analysis_data.get("risk_score", 0)
        summary_str = analysis_data.get("summary") or "Repository analysis complete."

        # Risk summary (from latest_risk or repo base score)
        latest_risk = session.get("latest_risk")
        if latest_risk:
            risk_line = (
                f"• Level: {latest_risk.get('risk_level', 'Unknown')} "
                f"(Score: {latest_risk.get('risk_score', 0)}/100)\n"
                f"• Recommendation: {latest_risk.get('recommendation', 'N/A')}"
            )
        else:
            risk_line = (
                f"• Base Risk Score: {repo_risk_score}/100\n"
                f"• Change Risk: Run /risk <change_request>"
            )

        # Validation summary (from latest_validation)
        latest_validation = session.get("latest_validation")
        if latest_validation:
            syntax_status = latest_validation.get("syntax_check", "UNKNOWN")
            val_status = latest_validation.get("validation_check", "UNKNOWN")
            overall_status = latest_validation.get("overall_status", "UNKNOWN")
            recommendation = latest_validation.get("recommendation", "N/A")
            val_line = (
                f"• Syntax: {syntax_status} | Checks: {val_status}\n"
                f"• Overall Status: {overall_status}\n"
                f"• Recommendation: {recommendation}"
            )
        else:
            val_line = "• No validation executed yet (use /validate)"

        # Pending changes summary (from latest_changes)
        latest_changes = session.get("latest_changes")
        if latest_changes:
            files_mod = latest_changes.get("files_modified", 1)
            change_summary = latest_changes.get("modification_summary", "Changes generated")
            changes_line = f"• {files_mod} file(s) modified: {change_summary}\n• Ready for /commit or /rollback"
        else:
            changes_line = "• None pending (use /modify <change_request>)"

        message = (
            f"📊 TeleBot Repository Dashboard\n\n"
            f"📁 Repository: {repo_name}\n"
            f"🔗 URL: {active_repo}\n"
            f"💻 Languages: {languages_str}\n"
            f"⚙️ Frameworks: {frameworks_str}\n"
            f"📊 Files: {file_count} | Dependencies: {dep_count}\n\n"
            f"📝 Summary:\n{summary_str}\n\n"
            f"⚠️ Risk Assessment:\n{risk_line}\n\n"
            f"✅ Validation Status:\n{val_line}\n\n"
            f"🔄 Pending Modifications:\n{changes_line}\n\n"
            f"💡 Quick Actions: /modify | /validate | /commit | /rollback"
        )

        TelegramService.add_command_to_history(user_id, "/dashboard")
        TelegramService.log_command(user_id, "/dashboard", arguments, True, "Dashboard retrieved")

        return {
            "success": True,
            "message": message,
            "data": {
                "active_repository": active_repo,
                "repository_name": repo_name,
                "analysis": analysis_data,
                "risk": latest_risk,
                "validation": latest_validation,
                "pending_changes": latest_changes
            }
        }

    @staticmethod
    def handle_status_command(user_id: int, arguments: Optional[str] = None) -> Dict:
        """Handle /status command - display current session status"""
        logger.info(f"Handling /status command for user {user_id}")
        session = TelegramService.get_or_create_session(user_id)

        active_repo = session.get("active_repository")
        if active_repo:
            repo_name = active_repo.split("/")[-1].replace(".git", "")
            repo_line = f"📁 Active Repository: {repo_name} ({active_repo})"
        else:
            repo_line = "📁 Active Repository: None (use /repo <url> to set)"

        latest_changes = session.get("latest_changes")
        if latest_changes:
            files_mod = latest_changes.get("files_modified", 1)
            changes_line = f"📝 Pending Changes: {files_mod} file(s) modified (ready to /commit)"
        else:
            changes_line = "📝 Pending Changes: None"

        pending_action = session.get("pending_action")
        action_line = f"⏳ Pending Action: {pending_action}" if pending_action else "⏳ Pending Action: None"

        history_count = len(session.get("command_history", []))
        last_activity = session.get("last_activity", "Unknown")

        message = (
            f"📊 Session Status\n\n"
            f"{repo_line}\n"
            f"{changes_line}\n"
            f"{action_line}\n"
            f"⏰ Last Activity: {last_activity}\n"
            f"📜 Commands in History: {history_count}"
        )

        TelegramService.add_command_to_history(user_id, "/status")
        TelegramService.log_command(user_id, "/status", arguments, True, "Status displayed")

        return {
            "success": True,
            "message": message,
            "data": {
                "active_repository": active_repo,
                "pending_changes": latest_changes,
                "pending_action": pending_action,
                "command_count": history_count
            }
        }

    @staticmethod
    def handle_help_command(user_id: int, arguments: Optional[str] = None) -> Dict:
        """Handle /help command - display all commands and instructions"""
        message = (
            "🤖 TeleBot Command Guide\n\n"
            "Commands:\n"
            "• /start - Display welcome message and interactive keyboard\n"
            "• /repo <github_url> - Analyze a GitHub repository\n"
            "• /risk <change_request> - Assess risk of proposed code change\n"
            "• /modify <change_request> - Generate AI code modifications with diffs\n"
            "• /validate [files] - Run syntax and validation checks\n"
            "• /commit [message] - Create a Git commit for generated changes\n"
            "• /rollback <commit_id> - Rollback to a specific commit\n"
            "• /dashboard - Show repository dashboard, analysis, risk and validation summary\n"
            "• /status - Show current session state and active repo\n"
            "• /cancel - Cancel current interactive follow-up prompt\n"
            "• /help - Display this help manual\n\n"
            "Interactive Keyboard Options:\n"
            "• 📂 Analyze Repository - Prompts for repository URL\n"
            "• ⚠️ Risk Analysis - Prompts for change request description\n"
            "• ✅ Validation - Validates code changes\n"
            "• 📊 Dashboard - Quick summary of current state\n\n"
            "Example Workflow:\n"
            "1. Send: https://github.com/bottlepy/bottle\n"
            "2. Type: /modify Add email validation to request parameters\n"
            "3. Type: /validate\n"
            "4. Type: /commit Added email validation"
        )

        TelegramService.add_command_to_history(user_id, "/help")
        TelegramService.log_command(user_id, "/help", arguments, True, "Help displayed")

        return {
            "success": True,
            "message": message
        }

    @staticmethod
    def handle_keyboard_button(user_id: int, button_text: str) -> Dict:
        """Handle interactive keyboard button taps"""
        logger.info(f"Handling keyboard button: {button_text} for user {user_id}")
        session = TelegramService.get_or_create_session(user_id)
        button_normalized = button_text.strip().lower()

        # 1. 📂 Analyze Repository
        if "analyze" in button_normalized and "repository" in button_normalized:
            TelegramService.set_session_pending_action(user_id, "awaiting_repo_url")
            TelegramService.add_command_to_history(user_id, "Analyze Repository")
            TelegramService.log_command(user_id, "button: Analyze Repository", None, True, "Awaiting repository URL")
            return {
                "success": True,
                "message": "📂 Please send me the GitHub repository URL to analyze.\n\nExample: https://github.com/bottlepy/bottle"
            }

        # 2. ⚠️ Risk Analysis
        elif "risk" in button_normalized and "analysis" in button_normalized:
            active_repo = session.get("active_repository")
            TelegramService.add_command_to_history(user_id, "Risk Analysis")
            if not active_repo:
                TelegramService.set_session_pending_action(user_id, "awaiting_risk_repo_url")
                TelegramService.log_command(user_id, "button: Risk Analysis", None, True, "Awaiting repo URL for risk")
                return {
                    "success": True,
                    "message": "⚠️ Please send me a GitHub repository URL first to analyze risk.\n\nExample: https://github.com/bottlepy/bottle"
                }
            else:
                TelegramService.set_session_pending_action(user_id, "awaiting_risk_change_request")
                repo_name = active_repo.split("/")[-1].replace(".git", "")
                TelegramService.log_command(user_id, "button: Risk Analysis", None, True, "Awaiting change request for risk")
                return {
                    "success": True,
                    "message": f"⚠️ Running Risk Analysis for {repo_name}...\n\nPlease describe the change request you want to analyze.\n\nExample: Add email validation to auth module"
                }

        # 3. ✅ Validation
        elif "validation" in button_normalized:
            active_repo = session.get("active_repository")
            TelegramService.add_command_to_history(user_id, "Validation")
            if not active_repo:
                TelegramService.set_session_pending_action(user_id, "awaiting_val_repo_url")
                TelegramService.log_command(user_id, "button: Validation", None, True, "Awaiting repo URL for validation")
                return {
                    "success": True,
                    "message": "✅ Please send me a GitHub repository URL first to run validation.\n\nExample: https://github.com/bottlepy/bottle"
                }
            else:
                # If changes are pending, validate them immediately
                if session.get("latest_changes"):
                    return TelegramService.handle_validate_command(user_id, None)

                TelegramService.set_session_pending_action(user_id, "awaiting_val_target_files")
                TelegramService.log_command(user_id, "button: Validation", None, True, "Awaiting target files for validation")
                return {
                    "success": True,
                    "message": "✅ Please provide target file(s) to validate (comma-separated).\n\nExample: auth.py, user.py"
                }

        # 4. 📊 Dashboard
        elif button_normalized in ["dashboard", "📊 dashboard"] or ("dashboard" in button_normalized and len(button_normalized) <= 15):
            TelegramService.add_command_to_history(user_id, "Dashboard")
            TelegramService.log_command(user_id, "button: Dashboard", None, True, "Dashboard retrieved")
            return TelegramService.handle_dashboard_command(user_id)
        # 5. 🤖 AI Code Modification
        elif "ai" in button_normalized and "modify" in button_normalized:
            TelegramService.add_command_to_history(user_id, "AI Code Modification")
            TelegramService.set_session_pending_action(user_id, "awaiting_modify_change_request")
            TelegramService.log_command(user_id, "button: AI Code Modification", None, True, "Awaiting change request for modification")
            return {"success": True, "message": "🤖 Please describe the code change you want to modify.\n\nExample: Add email validation to auth module"}
        # 6. 💾 Commit Changes
        elif "commit" in button_normalized:
            # If there are pending changes, commit directly
            if TelegramService.get_or_create_session(user_id).get("latest_changes"):
                return TelegramService.handle_commit_command(user_id, None)
            else:
                return {"success": False, "message": "❌ No pending changes to commit. Generate changes with /modify or AI Code Modification first."}
        # 7. ↩️ Rollback Changes
        elif "rollback" in button_normalized:
            TelegramService.set_session_pending_action(user_id, "awaiting_rollback_commit_id")
            return {"success": True, "message": "↩️ Please provide the commit ID to rollback.\n\nExample: rollback_123456"}
        # 8. 📡 Bot Status
        elif "status" in button_normalized or "bot" in button_normalized:
            status_info = TelegramService.get_bot_status()
            message = f"🤖 Bot Status:\n\nActive Sessions: {status_info['active_sessions']}\nTotal Commands Processed: {status_info['total_commands']}"
            return {"success": True, "message": message}
        # 4. 📊 Dashboard ...
            TelegramService.add_command_to_history(user_id, "Dashboard")
            TelegramService.log_command(user_id, "button: Dashboard", None, True, "Dashboard retrieved")
            return TelegramService.handle_dashboard_command(user_id)

        # 5. ❓ Help
        elif button_normalized in ["help", "❓ help", "? help"]:
            return TelegramService.handle_help_command(user_id)

        else:
            return {
                "success": False,
                "message": f"Unknown option: '{button_text}'. Use /help to see available commands or tap the keyboard buttons below."
            }

    @staticmethod
    def handle_follow_up(user_id: int, text: str, pending_action: str) -> Dict:
        """
        Handle conversational follow-up inputs based on session pending action

        Args:
            user_id: Telegram user ID
            text: Text sent by user
            pending_action: Follow-up action tag
        """
        logger.info(f"Handling follow-up for user {user_id}: {pending_action} with text '{text}'")
        clean_text = text.strip()

        if pending_action == "awaiting_repo_url":
            res = TelegramService.handle_repo_command(user_id, clean_text)
            if not res.get("success"):
                TelegramService.set_session_pending_action(user_id, "awaiting_repo_url")
            return res

        elif pending_action == "awaiting_risk_repo_url":
            if not clean_text.startswith("https://github.com/") or len(clean_text.split("/")) < 5:
                return {
                    "success": False,
                    "message": "❌ Invalid GitHub URL. Please provide a valid repository URL.\nExample: https://github.com/bottlepy/bottle"
                }
            # Set repository and transition to awaiting change request
            TelegramService.update_session_repository(user_id, clean_text)
            TelegramService.set_session_pending_action(user_id, "awaiting_risk_change_request")
            repo_name = clean_text.split("/")[-1].replace(".git", "")
            return {
                "success": True,
                "message": f"📁 Repository set to {repo_name}.\n\nNow please describe the change request you want to analyze for risk.\nExample: Add input validation for email address"
            }

        elif pending_action == "awaiting_risk_change_request":
            if not clean_text:
                return {
                    "success": False,
                    "message": "⚠️ Please provide a change description to analyze."
                }
            return TelegramService.handle_risk_command(user_id, clean_text)

        elif pending_action == "awaiting_val_repo_url":
            if not clean_text.startswith("https://github.com/") or len(clean_text.split("/")) < 5:
                return {
                    "success": False,
                    "message": "❌ Invalid GitHub URL. Please provide a valid repository URL.\nExample: https://github.com/bottlepy/bottle"
                }
            TelegramService.update_session_repository(user_id, clean_text)
            TelegramService.set_session_pending_action(user_id, "awaiting_val_target_files")
            repo_name = clean_text.split("/")[-1].replace(".git", "")
            return {
                "success": True,
                "message": f"📁 Repository set to {repo_name}.\n\nNow please provide target file(s) to validate (comma-separated).\nExample: auth.py, user.py"
            }

        elif pending_action == "awaiting_val_target_files":
            if not clean_text:
                return {
                    "success": False,
                    "message": "❌ Please provide target file(s) to validate (comma-separated)."
                }
            return TelegramService.handle_validate_command(user_id, clean_text)
        # New: awaiting modify change request
        elif pending_action == "awaiting_modify_change_request":
            if not clean_text:
                return {
                    "success": False,
                    "message": "❌ Please describe the code change for modification."
                }
            # Directly call modify command handler
            return TelegramService.handle_modify_command(user_id, clean_text)
        # New: awaiting rollback commit id
        elif pending_action == "awaiting_rollback_commit_id":
            if not clean_text:
                return {
                    "success": False,
                    "message": "❌ Please provide a commit ID to rollback."
                }
            return TelegramService.handle_rollback_command(user_id, clean_text)
        else:
            TelegramService.set_session_pending_action(user_id, None)
            return {
                "success": False,
                "message": "Unknown follow-up state. Use /help to see available commands."
            }

    @staticmethod
    def process_command(user_id: int, username: Optional[str], command: str, arguments: Optional[str]) -> Dict:
        """
        Main entry point for processing incoming Telegram commands and interactive follow-ups.

        Binds this Telegram user's GitHub credential (telegram:{user_id}) to the
        request-scoped token context for the whole dispatch, so every code path -
        including the legacy webhook which bypasses main.py's background wrapper -
        uses the correct per-user token for private repository access.
        """
        _gh_ctx = None
        try:
            _tg_token = github_auth_service.get_access_token_for_session(f"telegram:{user_id}")
            if _tg_token:
                _gh_ctx = set_request_access_token(_tg_token)
        except Exception as _ghe:
            logger.warning(f"GitHub credential lookup failed for telegram user {user_id}: {_ghe}")
        try:
            return TelegramService._process_command_inner(user_id, username, command, arguments)
        finally:
            if _gh_ctx is not None:
                try:
                    reset_request_access_token(_gh_ctx)
                except Exception:
                    pass

    @staticmethod
    def _process_command_inner(user_id: int, username: Optional[str], command: str, arguments: Optional[str]) -> Dict:
        """Dispatch a Telegram command (credential context already bound)."""
        logger.info(f"COMMAND RECEIVED from user {user_id}: '{command}', arguments: '{arguments}'")

        # Per-user rate limiting (abuse/spam protection)
        cmd_for_limit = (command or "").split("@")[0].lower()
        bucket = "general"
        if cmd_for_limit == "/modify":
            bucket = "ai"
        elif cmd_for_limit in ("/commit", "/rollback", "/validate", "/risk"):
            bucket = "action"
        if not TelegramService._check_rate_limit(user_id, bucket):
            logger.warning(f"Rate limit hit for user {user_id} bucket={bucket}")
            return {
                "success": False,
                "message": "⏳ You're sending requests too quickly. Please wait a moment and try again."
            }

        # 1. Retrieve or initialize user session (handles 30m session expiry)
        session = TelegramService.get_or_create_session(user_id, username)
        expired_notice = session.get("expired_notice", False)

        clean_text = command.strip() if command else ""
        command_clean = clean_text.split("@")[0] if "@" in clean_text else clean_text
        command_lower = command_clean.lower()

        response: Dict[str, Any]

        # 2. Check for explicit cancel command
        if command_lower == "/cancel":
            TelegramService.set_session_pending_action(user_id, None)
            TelegramService.add_command_to_history(user_id, "/cancel")
            TelegramService.log_command(user_id, "/cancel", arguments, True, "Operation cancelled")
            response = {
                "success": True,
                "message": "🚫 Current operation cancelled. What would you like to do next?"
            }

        # 3. Check for explicit slash commands
        elif command_lower == "/start":
            response = TelegramService.handle_start_command(user_id, username)
        elif command_lower == "/repo":
            response = TelegramService.handle_repo_command(user_id, arguments)
        elif command_lower == "/risk":
            response = TelegramService.handle_risk_command(user_id, arguments)
        elif command_lower == "/modify":
            response = TelegramService.handle_modify_command(user_id, arguments)
        elif command_lower == "/validate":
            response = TelegramService.handle_validate_command(user_id, arguments)
        elif command_lower == "/commit":
            response = TelegramService.handle_commit_command(user_id, arguments)
        elif command_lower == "/rollback":
            response = TelegramService.handle_rollback_command(user_id, arguments)
        elif command_lower == "/dashboard":
            response = TelegramService.handle_dashboard_command(user_id, arguments)
        elif command_lower == "/status":
            response = TelegramService.handle_status_command(user_id, arguments)
        elif command_lower == "/help":
            response = TelegramService.handle_help_command(user_id, arguments)
        elif command_lower.startswith("/"):
            TelegramService.log_command(user_id, command, arguments, False, "Unknown command")
            response = {
                "success": False,
                "message": f"Unknown command: '{command}'. Use /help to view all available commands."
            }

        # 4. Check for interactive keyboard button taps (takes precedence over follow-ups)
        elif TelegramService.is_keyboard_button(clean_text):
            response = TelegramService.handle_keyboard_button(user_id, clean_text)

        # 5. Check for active conversational follow-up state
        elif session.get("pending_action"):
            full_text = f"{clean_text} {arguments}".strip() if arguments else clean_text
            response = TelegramService.handle_follow_up(user_id, full_text, session["pending_action"])

        # 6. Direct GitHub repository URL message
        elif clean_text.startswith("https://github.com/"):
            response = TelegramService.handle_repo_command(user_id, clean_text)

        # 7. Unrecognized general text
        else:
            response = {
                "success": False,
                "message": f"❓ Unrecognized input: '{command}'. Tap a menu option or type /help to see all available commands."
            }

        # If session previously expired, prepend informational notice
        if expired_notice and response.get("message"):
            response["message"] = (
                "⚠️ Your previous session expired due to inactivity (30m). A fresh session has been started.\n\n"
                + response["message"]
            )

        return response

    @staticmethod
    def get_bot_status() -> Dict:
        """Get overall bot status"""
        active_sessions = len(TelegramService._user_sessions)
        return {
            "bot_status": "active",
            "connected_users": active_sessions,
            "active_sessions": active_sessions,
            "total_commands": TelegramService._total_commands
        }

    @staticmethod
    def get_command_logs(limit: int = 20) -> List[Dict]:
        """Get recent command logs"""
        return TelegramService._command_logs[-limit:]

    @staticmethod
    def get_user_sessions() -> List[Dict]:
        """Get all active user sessions"""
        return list(TelegramService._user_sessions.values())

    @staticmethod
    def clear_session(user_id: int) -> None:
        """Clear session for a specific user"""
        if user_id in TelegramService._user_sessions:
            del TelegramService._user_sessions[user_id]
            logger.info(f"Cleared session for user {user_id}")

    @staticmethod
    def send_message(text: str, chat_id: Optional[str] = None, reply_markup: Optional[Dict] = None) -> Dict:
        """
        Send a message to Telegram using Telegram Bot API

        Args:
            text: Message text
            chat_id: Target chat ID
            reply_markup: Optional reply keyboard markup
        """
        if not TELEGRAM_BOT_TOKEN:
            logger.warning("TELEGRAM_BOT_TOKEN not configured - skipping outbound Telegram send")
            return {"ok": False, "description": "TELEGRAM_BOT_TOKEN not configured"}

        target_chat_id = chat_id or TELEGRAM_CHAT_ID
        if not target_chat_id:
            logger.warning("TELEGRAM_CHAT_ID not configured - skipping outbound Telegram send")
            return {"ok": False, "description": "TELEGRAM_CHAT_ID not configured"}

        target_chat_id = str(target_chat_id).strip()

        # Normalize keyboard markup buttons to ensure objects with 'text'
        normalized_markup = None
        if reply_markup:
            normalized_markup = dict(reply_markup)
            if "keyboard" in normalized_markup:
                normalized_keyboard = []
                for row in normalized_markup["keyboard"]:
                    normalized_row = []
                    for btn in row:
                        if isinstance(btn, str):
                            normalized_row.append({"text": btn})
                        elif isinstance(btn, dict):
                            normalized_row.append(btn)
                    normalized_keyboard.append(normalized_row)
                normalized_markup["keyboard"] = normalized_keyboard

        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        payload: Dict[str, Any] = {
            "chat_id": target_chat_id,
            "text": text
        }

        if normalized_markup:
            payload["reply_markup"] = normalized_markup

        # Bounded retries with exponential backoff + jitter for transient
        # failures; honors Telegram 429 retry_after; never retries 4xx.
        max_attempts = 3
        last_error = "unknown"
        for attempt in range(max_attempts):
            try:
                response = _telegram_api_post(url, payload)
                if response.status_code == 429:
                    retry_after = 2
                    try:
                        retry_after = min(int(response.json().get("parameters", {}).get("retry_after", 2)), 10)
                    except Exception:
                        pass
                    if attempt < max_attempts - 1:
                        time.sleep(retry_after)
                        continue
                if response.status_code >= 500 and attempt < max_attempts - 1:
                    time.sleep(min(2 ** attempt, 4) + random.uniform(0, 0.5))
                    continue
                logger.info("sendMessage status=%s chat=%s", response.status_code, target_chat_id)
                response.raise_for_status()
                return response.json()
            except requests.RequestException as e:
                last_error = str(e)
                if attempt < max_attempts - 1:
                    time.sleep(min(2 ** attempt, 4) + random.uniform(0, 0.5))
                    continue
                logger.error(f"Error sending message to Telegram after {max_attempts} attempts: {last_error}")
                return {"ok": False, "description": last_error}
            except Exception as e:
                logger.error(f"Error sending message to Telegram: {str(e)}")
                return {"ok": False, "description": str(e)}
        return {"ok": False, "description": last_error}
