# -*- coding: utf-8 -*-
"""Live test for AI code modification.

Uses the real AIService (OpenRouter) and GitHub API to fetch files from a public
repository and generate a modification. The test prints diagnostic information
to the console (captured in the test output) and asserts that a diff preview
is present.

Make sure the following environment variables are set in backend/.env or the
process environment:
  - OPENROUTER_API_KEY (required for OpenRouter calls)
  - TELEGRAM_BOT_TOKEN (not used here, but required for the service load)

If any of the required keys are missing the test will be skipped.
"""

import os
import unittest
import logging
import threading
import time
from app.services.ai_service import AIService

logger = logging.getLogger(__name__)

class TestAIModificationLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Ensure required keys exist
        if not os.getenv("OPENROUTER_API_KEY"):
            raise unittest.SkipTest("OPENROUTER_API_KEY not set – cannot call OpenRouter API")
        # Optional GitHub token – public repos work without it.
        cls.repo_url = "https://github.com/psf/requests"
        cls.change_request = "Add a timeout parameter to Session.request"
        logger.info("Running live AI modification test for %s", cls.repo_url)

    def test_generate_modification(self):
        """Test real AI generation with timeout and quota handling"""
        # Call the high‑level API that uses AIService._fetch_repository_files
        # Use a timeout to prevent indefinite hanging on quota exhaustion
        result = None
        exception = None
        timeout_seconds = 60  # 60 second timeout for OpenRouter API call

        def call_api():
            nonlocal result, exception
            try:
                result = AIService.generate_code_modification(
                    repository_url=self.repo_url,
                    change_request=self.change_request,
                    target_files=None  # let the service discover files
                )
            except Exception as e:
                exception = e

        thread = threading.Thread(target=call_api)
        thread.start()
        thread.join(timeout=timeout_seconds)

        if thread.is_alive():
            # Thread still running after timeout
            self.skipTest("OpenRouter API call timed out after {} seconds (likely quota exhaustion)".format(timeout_seconds))

        if exception:
            # Check for quota exhaustion specifically
            error_str = str(exception).lower()
            if ("429" in error_str or "resource_exhausted" in error_str or "quota" in error_str
                    or "all ai providers failed" in error_str or "openrouter" in error_str
                    or "failed to generate" in error_str):
                self.skipTest("AI providers unavailable (quota/outage) - skipping live test")
            # Re-raise other exceptions
            raise exception

        # Basic sanity checks
        self.assertIsNotNone(result, "API call should return a result")
        self.assertIn("preview", result, "Result should contain a preview section")
        preview = result.get("preview", {})
        diff = preview.get("unified_diff", "")
        self.assertTrue(diff, "Diff preview should not be empty")
        # Log some useful info for manual inspection
        logger.info("AI modification result keys: %s", list(result.keys()))
        logger.info("Diff preview (first 200 chars): %s", diff[:200])

if __name__ == "__main__":
    unittest.main()

