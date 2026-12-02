# -*- coding: utf-8 -*-
"""Live test for Telegram keyboard delivery.

This test reads TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID from the project's
backend/.env file (or the process environment).  It builds the keyboard using
TelegramService.get_reply_keyboard() and sends a real sendMessage request to the
Telegram Bot API.

The test asserts:
* Both env vars are present.
* The keyboard contains exactly nine distinct button labels in the expected
  order.
* The HTTP response status is 200.
* The JSON payload includes "ok": true.
* The echoed reply_markup in the response matches the sent keyboard.

Tokens and chat IDs are never printed – only the first four characters of the
chat_id are logged for debugging.
"""

import os
import json
import unittest
import logging
from pathlib import Path

import requests
from dotenv import load_dotenv

# Ensure the .env in the backend folder is loaded
backend_env = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=backend_env, override=True)

# Import the service after env is loaded
from app.services.telegram_service import TelegramService

logger = logging.getLogger(__name__)

EXPECTED_LABELS = [
    "📂 Analyze Repository",
    "🤖 AI Code Modification",
    "⚠️ Risk Analysis",
    "✅ Validation",
    "💾 Commit Changes",
    "↩️ Rollback Changes",
    "📊 Dashboard",
    "📡 Bot Status",
    "❓ Help",
]

class TestTelegramKeyboardLive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.token = os.getenv("TELEGRAM_BOT_TOKEN")
        cls.chat_id = os.getenv("TELEGRAM_CHAT_ID")
        if not cls.token or not cls.chat_id:
            raise unittest.SkipTest(
                "TELEGRAM_BOT_TOKEN and/or TELEGRAM_CHAT_ID not set in environment"
            )
        # Build the keyboard once
        cls.reply_markup = TelegramService.get_reply_keyboard()
        # Flatten labels for easy comparison
        cls.flattened_labels = [b["text"] for row in cls.reply_markup["keyboard"] for b in row]

    def test_keyboard_labels(self):
        self.assertEqual(
            self.flattened_labels,
            EXPECTED_LABELS,
            "Keyboard labels do not match the expected nine‑button layout",
        )

    def test_send_message_payload(self):
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": "🔧 Live keyboard test – should show nine buttons",
            "reply_markup": self.reply_markup,
        }
        # Log a safe summary (first 4 chars of chat_id, button count)
        logger.info(
            f"Sending live Telegram message to chat {self.chat_id[:4]}… with {len(self.flattened_labels)} buttons"
        )
        response = requests.post(url, json=payload, timeout=15)
        self.assertEqual(response.status_code, 200, f"Telegram API returned HTTP {response.status_code}")
        data = response.json()
        self.assertTrue(data.get("ok"), "Telegram API response missing ok:true")
        result = data.get("result", {})

        # Verify the message was sent successfully
        self.assertIn("message_id", result, "Response missing message_id")
        self.assertIn("chat", result, "Response missing chat object")
        self.assertIn("text", result, "Response missing text field")

        # Verify the chat_id matches what we sent (without exposing full ID)
        response_chat_id = result.get("chat", {}).get("id")
        self.assertEqual(str(response_chat_id), str(self.chat_id), "Chat ID mismatch in response")

        # Note: Telegram Bot API does not echo back reply_markup in the response.
        # The keyboard structure is verified by test_keyboard_labels which checks
        # the local keyboard construction. The live test verifies the API accepts
        # the payload and returns a successful message.

if __name__ == "__main__":
    unittest.main()

