"""
Tests for Testing Service with real Python syntax validation
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from app.services.testing_service import TestingService


def test_syntax_check_valid_python():
    """Test syntax check with valid Python code"""
    valid_code = """
def hello_world():
    print("Hello, World!")
    return 42

class Calculator:
    def add(self, a, b):
        return a + b
"""

    result = TestingService.run_syntax_check(valid_code)

    assert result["status"] == "PASS"
    assert len(result["issues"]) == 0

    print("Test passed - Valid Python syntax check")


def test_syntax_check_invalid_python():
    """Test syntax check with invalid Python code"""
    invalid_code = """
def hello_world()
    print("Hello, World!")
    # Missing colon after function definition
"""

    result = TestingService.run_syntax_check(invalid_code)

    assert result["status"] == "FAIL"
    assert len(result["issues"]) > 0
    assert "Syntax error" in result["issues"][0]
    assert "line" in result["issues"][0].lower()

    print(f"Test passed - Invalid Python syntax detected: {result['issues'][0]}")


def test_syntax_check_empty_preview():
    """Test syntax check with empty preview"""
    empty_code = ""

    result = TestingService.run_syntax_check(empty_code)

    assert result["status"] == "FAIL"
    assert len(result["issues"]) > 0
    assert "empty" in result["issues"][0].lower() or "whitespace" in result["issues"][0].lower()

    print("Test passed - Empty preview detected")


def test_syntax_check_whitespace_only():
    """Test syntax check with whitespace-only preview"""
    whitespace_code = "   \n\n\t   \n"

    result = TestingService.run_syntax_check(whitespace_code)

    assert result["status"] == "FAIL"
    assert len(result["issues"]) > 0
    assert "empty" in result["issues"][0].lower() or "whitespace" in result["issues"][0].lower()

    print("Test passed - Whitespace-only preview detected")


def test_syntax_check_complex_valid_python():
    """Test syntax check with complex valid Python code"""
    complex_code = """
import asyncio
from typing import List, Optional

async def fetch_data(url: str) -> Optional[dict]:
    try:
        # Simulate async data fetching
        await asyncio.sleep(0.1)
        return {"status": "success", "data": "sample"}
    except Exception as e:
        print(f"Error: {e}")
        return None

class DataProcessor:
    def __init__(self, items: List[str]):
        self.items = items

    @property
    def processed(self):
        return [item.upper() for item in self.items]
"""

    result = TestingService.run_syntax_check(complex_code)

    assert result["status"] == "PASS"
    assert len(result["issues"]) == 0

    print("Test passed - Complex valid Python syntax check")


def test_syntax_check_mismatched_brackets():
    """Test syntax check with mismatched brackets"""
    invalid_code = """
def calculate():
    result = [1, 2, 3
    return sum(result)
"""

    result = TestingService.run_syntax_check(invalid_code)

    assert result["status"] == "FAIL"
    assert len(result["issues"]) > 0
    assert "Syntax error" in result["issues"][0]

    print(f"Test passed - Mismatched brackets detected: {result['issues'][0]}")


def test_validate_change_valid_code():
    """Test complete validation with valid code"""
    valid_code = """
def authenticate_user(username, password):
    if validate_credentials(username, password):
        return generate_token(username)
    return None
"""

    result = TestingService.validate_change(
        target_files=["auth.py"],
        risk_level="Medium",
        preview=valid_code
    )

    assert result["syntax_check"] == "PASS"
    assert result["overall_status"] in ["READY", "NEEDS_REVIEW"]

    print("Test passed - Complete validation with valid code")


def test_validate_change_invalid_code():
    """Test complete validation with invalid code"""
    invalid_code = """
def authenticate_user(username, password)
    if validate_credentials(username, password):
        return generate_token(username)
"""

    result = TestingService.validate_change(
        target_files=["auth.py"],
        risk_level="Medium",
        preview=invalid_code
    )

    assert result["syntax_check"] == "FAIL"
    assert result["overall_status"] == "FAILED"
    assert len(result["issues"]) > 0

    print(f"Test passed - Complete validation with invalid code: {result['issues'][0]}")


def test_validate_change_empty_preview():
    """Test complete validation with empty preview"""
    result = TestingService.validate_change(
        target_files=["auth.py"],
        risk_level="Low",
        preview=""
    )

    assert result["syntax_check"] == "FAIL"
    assert result["overall_status"] == "FAILED"
    assert any("empty" in issue.lower() or "whitespace" in issue.lower() for issue in result["issues"])

    print("Test passed - Complete validation with empty preview")


if __name__ == "__main__":
    print("Running Testing Service Tests...")
    print("\n1. Testing syntax check with valid Python...")
    test_syntax_check_valid_python()

    print("\n2. Testing syntax check with invalid Python...")
    test_syntax_check_invalid_python()

    print("\n3. Testing syntax check with empty preview...")
    test_syntax_check_empty_preview()

    print("\n4. Testing syntax check with whitespace-only preview...")
    test_syntax_check_whitespace_only()

    print("\n5. Testing syntax check with complex valid Python...")
    test_syntax_check_complex_valid_python()

    print("\n6. Testing syntax check with mismatched brackets...")
    test_syntax_check_mismatched_brackets()

    print("\n7. Testing complete validation with valid code...")
    test_validate_change_valid_code()

    print("\n8. Testing complete validation with invalid code...")
    test_validate_change_invalid_code()

    print("\n9. Testing complete validation with empty preview...")
    test_validate_change_empty_preview()

    print("\nAll tests completed successfully!")
