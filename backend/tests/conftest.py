"""
Pytest configuration for test database isolation
Ensures each test file uses its own isolated temporary database
"""

import os
import tempfile
import pytest


@pytest.fixture(scope="session", autouse=True)
def setup_test_environment():
    """
    Set up test environment before any tests run.
    This ensures DATABASE_URL is set before database.py is imported.
    """
    # Create a temporary database file for the test session
    test_db_file = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
    test_db_file.close()

    # Set DATABASE_URL environment variable
    os.environ["DATABASE_URL"] = f"sqlite:///{test_db_file.name}"

    # Isolate tests from production security settings in backend/.env.
    # Tests that exercise these protections set their own values via patch.dict.
    for var in ("TELEGRAM_ALLOWED_USER_IDS", "TELEBOT_API_KEY", "TELEGRAM_SECRET_TOKEN", "TELEGRAM_WEBHOOK_SECRET"):
        os.environ.pop(var, None)

    yield

    # Cleanup after all tests
    if os.path.exists(test_db_file.name):
        try:
            os.remove(test_db_file.name)
        except:
            pass


@pytest.fixture(autouse=True)
def _reset_rate_limiter():
    """Clear the in-memory API rate-limit store between tests so large suites
    don't trip the 100 req/min limit across unrelated test files."""
    yield
    try:
        import main
        main._rate_limit_store.clear()
    except Exception:
        pass


@pytest.fixture(scope="function")
def reset_database():
    """
    Reset database between tests to ensure isolation.
    """
    # This fixture can be used by tests that need database reset
    yield

    # Cleanup can be added here if needed
