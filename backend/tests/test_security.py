"""
Security tests for TELEBOT
Tests path traversal, rate limiting, and file validation
"""

import unittest
import os
import tempfile
import shutil
from unittest.mock import patch, MagicMock
from app.services.commit_service import CommitService
from app.services.github import GitHubService
from app.services.workspace_service import WorkspaceService
from git import Repo
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.db.database import Base
from app.db.models import Commit as CommitModel, Rollback as RollbackModel, Workspace


class TestSecurity(unittest.TestCase):
    """Test security features"""

    def test_validate_file_path_rejects_path_traversal(self):
        """Test that file validation rejects path traversal attempts"""
        with tempfile.TemporaryDirectory() as temp_dir:
            # Test ".." in path
            with self.assertRaises(ValueError) as context:
                CommitService._validate_file_path("../etc/passwd", temp_dir)
            self.assertIn("path traversal", str(context.exception))

            # Test absolute path
            with self.assertRaises(ValueError) as context:
                CommitService._validate_file_path("/etc/passwd", temp_dir)
            self.assertIn("path traversal", str(context.exception))

    def test_validate_file_path_rejects_outside_repository(self):
        """Test that file validation rejects paths outside repository"""
        with tempfile.TemporaryDirectory() as temp_dir:
            # Create a subdirectory
            repo_dir = os.path.join(temp_dir, "repo")
            os.makedirs(repo_dir)

            # Try to access parent directory - caught by path traversal check first
            with self.assertRaises(ValueError) as context:
                CommitService._validate_file_path("../outside", repo_dir)
            self.assertIn("path traversal", str(context.exception))

    def test_validate_file_path_accepts_valid_paths(self):
        """Test that file validation accepts valid paths"""
        with tempfile.TemporaryDirectory() as temp_dir:
            # Valid relative paths should pass
            try:
                CommitService._validate_file_path("src/app.py", temp_dir)
                CommitService._validate_file_path("test.py", temp_dir)
                CommitService._validate_file_path("docs/README.md", temp_dir)
            except ValueError:
                self.fail("Valid file path should not raise ValueError")

    def test_database_path_is_absolute(self):
        """Test that database path uses absolute path"""
        from app.db.database import SQLALCHEMY_DATABASE_URL

        # Should start with sqlite:/// (absolute path)
        self.assertTrue(SQLALCHEMY_DATABASE_URL.startswith("sqlite:///"))
        # Should not contain ".." (relative path)
        self.assertNotIn("..", SQLALCHEMY_DATABASE_URL)

    def test_test_database_is_isolated(self):
        """Test that test database uses temporary isolated database"""
        # Create a temporary test database
        with tempfile.NamedTemporaryFile(delete=False, suffix=".db") as tmp_db:
            tmp_db.close()

            try:
                # Create test engine
                test_engine = create_engine(f"sqlite:///{tmp_db.name}", connect_args={"check_same_thread": False})
                TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

                # Create tables
                Base.metadata.create_all(bind=test_engine)

                # Verify tables exist
                db = TestSessionLocal()
                try:
                    # Test that we can query the workspace table
                    workspaces = db.query(Workspace).all()
                    self.assertIsInstance(workspaces, list)

                    # Test that we can query the commit table
                    commits = db.query(CommitModel).all()
                    self.assertIsInstance(commits, list)

                    # Test that we can query the rollback table
                    rollbacks = db.query(RollbackModel).all()
                    self.assertIsInstance(rollbacks, list)
                finally:
                    db.close()
                    # Clean up
                    Base.metadata.drop_all(bind=test_engine)
                    test_engine.dispose()
                    try:
                        os.remove(tmp_db.name)
                    except PermissionError:
                        # On Windows, file may still be locked; try to remove after a short delay
                        import time
                        time.sleep(0.1)
                        try:
                            os.remove(tmp_db.name)
                        except:
                            pass
            except Exception as e:
                self.fail(f"Test database isolation failed: {e}")

    def test_database_session_lifecycle(self):
        """Test that database sessions are correctly created and closed"""
        with tempfile.NamedTemporaryFile(delete=False, suffix=".db") as tmp_db:
            tmp_db.close()

            try:
                test_engine = create_engine(f"sqlite:///{tmp_db.name}", connect_args={"check_same_thread": False})
                TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

                Base.metadata.create_all(bind=test_engine)

                # Test session creation and closure
                db = TestSessionLocal()
                self.assertIsNotNone(db)

                # Test basic operations
                workspace = Workspace(
                    repository_url="https://github.com/test/repo",
                    workspace_path="/tmp/test",
                    active_branch="main"
                )
                db.add(workspace)
                db.commit()

                # Verify the record was created
                retrieved = db.query(Workspace).filter(Workspace.repository_url == "https://github.com/test/repo").first()
                self.assertIsNotNone(retrieved)
                self.assertEqual(retrieved.workspace_path, "/tmp/test")

                # Test rollback
                workspace.is_locked = True
                db.rollback()

                # Verify rollback worked
                db.refresh(retrieved)
                self.assertFalse(retrieved.is_locked)

                db.close()

                # Clean up
                Base.metadata.drop_all(bind=test_engine)
                test_engine.dispose()
                try:
                    os.remove(tmp_db.name)
                except PermissionError:
                    # On Windows, file may still be locked; try to remove after a short delay
                    import time
                    time.sleep(0.1)
                    try:
                        os.remove(tmp_db.name)
                    except:
                        pass
            except Exception as e:
                self.fail(f"Database session lifecycle test failed: {e}")

    def test_commit_and_rollback_operations(self):
        """Test that commit and rollback operations work correctly"""
        with tempfile.NamedTemporaryFile(delete=False, suffix=".db") as tmp_db:
            tmp_db.close()

            try:
                test_engine = create_engine(f"sqlite:///{tmp_db.name}", connect_args={"check_same_thread": False})
                TestSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

                Base.metadata.create_all(bind=test_engine)

                db = TestSessionLocal()
                try:
                    # Create a workspace
                    workspace = Workspace(
                        repository_url="https://github.com/test/repo",
                        workspace_path="/tmp/test",
                        active_branch="main"
                    )
                    db.add(workspace)
                    db.commit()

                    # Create a commit
                    commit = CommitModel(
                        commit_id="test_commit_123",
                        git_sha="abc123",
                        repository_url="https://github.com/test/repo",
                        change_request="Test change",
                        target_files='["test.py"]',
                        risk_level="Low",
                        preview="{}",
                        validation_status="READY",
                        status="COMMITTED",
                        branch="main"
                    )
                    db.add(commit)
                    db.commit()

                    # Verify commit was created
                    retrieved_commit = db.query(CommitModel).filter(CommitModel.commit_id == "test_commit_123").first()
                    self.assertIsNotNone(retrieved_commit)
                    self.assertEqual(retrieved_commit.git_sha, "abc123")

                    # Create a rollback
                    rollback = RollbackModel(
                        rollback_commit_id="test_rollback_123",
                        git_sha="def456",
                        original_commit_id="test_commit_123",
                        repository_url="https://github.com/test/repo",
                        status="ROLLED_BACK",
                        branch="main"
                    )
                    db.add(rollback)

                    # Update commit status
                    retrieved_commit.status = "ROLLED_BACK"
                    db.commit()

                    # Verify rollback was created
                    retrieved_rollback = db.query(RollbackModel).filter(RollbackModel.original_commit_id == "test_commit_123").first()
                    self.assertIsNotNone(retrieved_rollback)
                    self.assertEqual(retrieved_rollback.git_sha, "def456")

                    # Verify commit status was updated
                    db.refresh(retrieved_commit)
                    self.assertEqual(retrieved_commit.status, "ROLLED_BACK")

                finally:
                    db.close()

                # Clean up
                Base.metadata.drop_all(bind=test_engine)
                test_engine.dispose()
                try:
                    os.remove(tmp_db.name)
                except PermissionError:
                    # On Windows, file may still be locked; try to remove after a short delay
                    import time
                    time.sleep(0.1)
                    try:
                        os.remove(tmp_db.name)
                    except:
                        pass
            except Exception as e:
                self.fail(f"Commit and rollback operations test failed: {e}")

    def test_path_traversal_protection_preserved(self):
        """Test that path traversal protection is preserved in commit service"""
        with tempfile.TemporaryDirectory() as temp_dir:
            # Create a subdirectory
            repo_dir = os.path.join(temp_dir, "repo")
            os.makedirs(repo_dir)

            # Test various path traversal attempts
            malicious_paths = [
                "../etc/passwd",
                "../../etc/passwd",
                "../../../etc/passwd",
                "/etc/passwd",
                "C:\\Windows\\System32\\config\\sam",
                "..\\..\\..\\Windows\\System32\\config\\sam"
            ]

            for malicious_path in malicious_paths:
                with self.assertRaises(ValueError, msg=f"Path traversal not detected for: {malicious_path}"):
                    CommitService._validate_file_path(malicious_path, repo_dir)

    def test_valid_file_modification(self):
        """Test that valid file modifications work correctly"""
        with tempfile.TemporaryDirectory() as temp_dir:
            # Create a test repository structure
            repo_dir = os.path.join(temp_dir, "repo")
            os.makedirs(repo_dir)

            # Test valid file paths
            valid_paths = [
                "src/app.py",
                "test.py",
                "docs/README.md",
                "config/settings.json",
                "src/components/Button.jsx"
            ]

            for valid_path in valid_paths:
                try:
                    CommitService._validate_file_path(valid_path, repo_dir)
                except ValueError as e:
                    self.fail(f"Valid path {valid_path} was rejected: {e}")


class TestRepositoryUrlValidation(unittest.TestCase):
    """Regression tests for strict GitHub URL validation (token exfiltration fix)"""

    def test_rejects_non_github_host_with_github_path(self):
        """https://evil.com/github.com/a/b must NOT pass as a GitHub URL"""
        for bad_url in [
            "https://evil.com/github.com/a/b",
            "https://github.com.evil.com/a/b",
            "https://notgithub.com/a/b",
            "file:///tmp/github.com/a/b",
            "git://github.com/a/b",
            "https://user:pass@github.com/a/b",
            "notaurl",
            "https://github.com/onlyowner",
        ]:
            with self.assertRaises(ValueError, msg=f"Should reject: {bad_url}"):
                GitHubService.extract_owner_repo_from_url(bad_url)

    def test_accepts_valid_github_urls(self):
        for good_url in [
            "https://github.com/owner/repo",
            "https://github.com/owner/repo.git",
            "http://github.com/owner/repo",
            "https://github.com/owner/repo/tree/main",
            "https://www.github.com/owner/repo",
        ]:
            owner, repo = GitHubService.extract_owner_repo_from_url(good_url)
            self.assertEqual(owner, "owner")
            self.assertEqual(repo, "repo")

    def test_auth_url_not_embedded_for_non_github_host(self):
        """GITHUB_TOKEN must never be embedded into a non-github.com clone URL"""
        with patch.dict(os.environ, {"GITHUB_TOKEN": "secret-token-123"}):
            evil_url = "https://evil.com/github.com/a/b"
            result = WorkspaceService._get_auth_url(evil_url)
            self.assertEqual(result, evil_url)
            self.assertNotIn("secret-token-123", result)

            good_url = "https://github.com/a/b"
            result = WorkspaceService._get_auth_url(good_url)
            self.assertIn("secret-token-123", result)


class TestRateLimitingAndApiKey(unittest.TestCase):
    """Regression tests for working rate limiting and optional API key auth"""

    def test_rate_limiter_blocks_after_limit(self):
        from main import check_rate_limit, RATE_LIMIT_REQUESTS

        ip = "192.0.2.99"  # unique test IP
        for _ in range(RATE_LIMIT_REQUESTS):
            self.assertTrue(check_rate_limit(ip))
        self.assertFalse(check_rate_limit(ip))

    def test_api_key_disabled_when_unset(self):
        from main import require_api_key

        class FakeRequest:
            headers = {}

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TELEBOT_API_KEY", None)
            # Should not raise when TELEBOT_API_KEY is not configured
            require_api_key(FakeRequest())

    def test_api_key_enforced_when_configured(self):
        from main import require_api_key
        from fastapi import HTTPException

        class FakeRequest:
            def __init__(self, headers):
                self.headers = headers

        with patch.dict(os.environ, {"TELEBOT_API_KEY": "test-secret-key"}):
            # Missing key -> 401
            with self.assertRaises(HTTPException) as ctx:
                require_api_key(FakeRequest({}))
            self.assertEqual(ctx.exception.status_code, 401)

            # Wrong key -> 401
            with self.assertRaises(HTTPException):
                require_api_key(FakeRequest({"X-API-Key": "wrong"}))

            # Correct X-API-Key -> allowed
            require_api_key(FakeRequest({"X-API-Key": "test-secret-key"}))

            # Correct Bearer token -> allowed
            require_api_key(FakeRequest({"Authorization": "Bearer test-secret-key"}))


class TestTelegramUserAuthorization(unittest.TestCase):
    """Regression tests for Telegram user allowlist on sensitive commands"""

    def test_authorized_when_no_allowlist_configured(self):
        from app.services.telegram_service import TelegramService

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TELEGRAM_ALLOWED_USER_IDS", None)
            self.assertTrue(TelegramService.is_user_authorized(12345))
            self.assertTrue(TelegramService.is_user_authorized(99999))

    def test_authorization_enforced_when_allowlist_configured(self):
        from app.services.telegram_service import TelegramService

        with patch.dict(os.environ, {"TELEGRAM_ALLOWED_USER_IDS": "111, 222"}):
            self.assertTrue(TelegramService.is_user_authorized(111))
            self.assertTrue(TelegramService.is_user_authorized(222))
            self.assertFalse(TelegramService.is_user_authorized(333))

    def test_commit_blocked_for_unauthorized_user(self):
        from app.services.telegram_service import TelegramService

        with patch.dict(os.environ, {"TELEGRAM_ALLOWED_USER_IDS": "111"}):
            result = TelegramService.handle_commit_command(333, None)
            self.assertFalse(result["success"])
            self.assertIn("not authorized", result["message"].lower())


class TestPromptInjectionDefenses(unittest.TestCase):
    """Regression tests for AI prompt-injection hardening"""

    def test_prompt_marks_repo_content_as_untrusted(self):
        from app.services.ai_service import AIService

        mock_response = MagicMock()
        choice = MagicMock()
        choice.message.content = (
            '{"target_files": [], "reasoning": "r", '
            '"modification_summary": "s", "changes": []}'
        )
        mock_response.choices = [choice]

        with patch('app.services.ai_service.client') as mock_client:
            mock_client.chat.completions.create.return_value = mock_response
            AIService._call_ai_api("add a function", {"app.py": "print('hi')"})

            call_kwargs = mock_client.chat.completions.create.call_args
            messages = call_kwargs.kwargs.get("messages") or call_kwargs[1].get("messages")
            prompt = messages[1]["content"]

            self.assertIn("<untrusted_file", prompt)
            self.assertIn("</untrusted_file>", prompt)
            self.assertIn("DATA ONLY", prompt)
            self.assertIn("app.py", prompt)

    def test_ai_changes_filtered_to_fetched_files(self):
        from app.services.ai_service import AIService

        ai_reply = {
            "changes": [
                {"file": "app.py", "line": 1, "old": "x = 1", "new": "x = 2"},
                {"file": "etc/passwd", "line": 1, "old": "a", "new": "b"},
            ]
        }

        with patch.object(AIService, '_fetch_repository_files', return_value={"app.py": "x = 1"}), \
             patch.object(AIService, '_call_ai_api_for_code_generation', return_value=ai_reply):
            result = AIService.generate_code_changes(
                "https://github.com/owner/repo", "change it", ["app.py"]
            )

        files = {c["file"] for c in result["changes"]}
        self.assertEqual(files, {"app.py"})


class TestCommitRequestUrlValidation(unittest.TestCase):
    """Regression test: commit schema rejects non-GitHub repository URLs"""

    def test_commit_request_rejects_evil_url(self):
        from pydantic import ValidationError
        from app.schemas.commit import CommitRequest

        with self.assertRaises(ValidationError):
            CommitRequest(
                repository_url="https://evil.com/github.com/a/b",
                change_request="test",
                target_files=["a.py"],
                risk_level="Low",
                preview="{}",
                validation_status="READY",
            )

    def test_commit_request_accepts_github_url(self):
        from app.schemas.commit import CommitRequest

        req = CommitRequest(
            repository_url="https://github.com/owner/repo",
            change_request="test",
            target_files=["a.py"],
            risk_level="Low",
            preview="{}",
            validation_status="READY",
        )
        self.assertEqual(req.repository_url, "https://github.com/owner/repo")


if __name__ == "__main__":
    unittest.main()
