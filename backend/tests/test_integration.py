"""
Integration tests for AI modification and validation workflow
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from unittest.mock import Mock, patch
from app.services.ai_service import AIService
from app.services.testing_service import TestingService

TEST_REPO_URL = "https://github.com/psf/requests"


def test_ai_analysis_to_validation_integration():
    """Test complete workflow from AI analysis to validation"""
    # Mock OpenRouter response with code changes
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "target_files": ["auth.py"],
        "reasoning": "Authentication module needs email validation",
        "modification_summary": "Add email validation to authentication",
        "changes": [
            {
                "file": "auth.py",
                "line": 10,
                "old": "email = user.email",
                "new": "validated_email = validate_email(user.email)"
            }
        ]
    }"""

    with patch('app.services.ai_service.client') as mock_client, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.return_value = mock_response
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "auth.py", "type": "file", "children": []}
            ]
        }
        mock_github.get_file_content.return_value = "# auth file"

        # Step 1: Get AI analysis
        ai_result = AIService.analyze_modification(
            repository_url=TEST_REPO_URL,
            change_request="Add email validation"
        )

        # Verify AI response structure
        assert "target_files" in ai_result
        assert "preview" in ai_result
        assert ai_result["target_files"] == ["auth.py"]

        # Verify preview contains actual code
        assert "validated_email = validate_email(user.email)" in ai_result["preview"]

        # Step 2: Validate the generated code
        validation_result = TestingService.validate_change(
            target_files=ai_result["target_files"],
            risk_level="Medium",
            preview=ai_result["preview"]
        )

        # Verify validation response structure
        assert "syntax_check" in validation_result
        assert "validation_check" in validation_result
        assert "overall_status" in validation_result
        assert "recommendation" in validation_result
        assert "issues" in validation_result

        # The code should pass syntax check (it's valid Python)
        assert validation_result["syntax_check"] == "PASS"

        print("Test passed - AI analysis to validation integration workflow")


def test_ai_analysis_with_invalid_code_validation():
    """Test validation with invalid Python code from AI"""
    # Mock OpenRouter response with invalid Python code
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "target_files": ["auth.py"],
        "reasoning": "Authentication module needs validation",
        "modification_summary": "Add validation",
        "changes": [
            {
                "file": "auth.py",
                "line": 10,
                "old": "email = user.email",
                "new": "def validate(email)  # Missing colon"
            }
        ]
    }"""

    with patch('app.services.ai_service.client') as mock_client, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.return_value = mock_response
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "auth.py", "type": "file", "children": []}
            ]
        }
        mock_github.get_file_content.return_value = "# auth file"

        # Step 1: Get AI analysis
        ai_result = AIService.analyze_modification(
            repository_url=TEST_REPO_URL,
            change_request="Add validation"
        )

        # Step 2: Validate the generated code
        validation_result = TestingService.validate_change(
            target_files=ai_result["target_files"],
            risk_level="Medium",
            preview=ai_result["preview"]
        )

        # The invalid code should fail syntax check
        assert validation_result["syntax_check"] == "FAIL"
        assert validation_result["overall_status"] == "FAILED"
        assert len(validation_result["issues"]) > 0
        assert "Syntax error" in validation_result["issues"][0]

        print("Test passed - Invalid code from AI correctly detected")


def test_ai_analysis_with_no_code_changes():
    """Test validation when AI returns no code changes (backward compatibility)"""
    # Mock OpenRouter response without changes array
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "target_files": ["config.py"],
        "reasoning": "Configuration needs to be updated for the new feature",
        "modification_summary": "Update configuration settings",
        "changes": []
    }"""

    with patch('app.services.ai_service.client') as mock_client, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.return_value = mock_response
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "config.py", "type": "file", "children": []}
            ]
        }
        mock_github.get_file_content.return_value = "# config file"

        # Step 1: Get AI analysis
        ai_result = AIService.analyze_modification(
            repository_url=TEST_REPO_URL,
            change_request="Update configuration"
        )

        # Verify preview contains reasoning (backward compatibility)
        assert "Configuration needs to be updated" in ai_result["preview"]

        # Step 2: Validate the preview (reasoning text, not code)
        validation_result = TestingService.validate_change(
            target_files=ai_result["target_files"],
            risk_level="Medium",
            preview=ai_result["preview"]
        )

        # Text reasoning should fail syntax check (not valid Python)
        assert validation_result["syntax_check"] == "FAIL"
        assert "empty" in validation_result["issues"][0].lower() or "Syntax error" in validation_result["issues"][0]

        print("Test passed - Backward compatibility maintained for reasoning-only responses")


if __name__ == "__main__":
    print("Running Integration Tests...")
    print("\n1. Testing AI analysis to validation integration...")
    test_ai_analysis_to_validation_integration()

    print("\n2. Testing AI analysis with invalid code validation...")
    test_ai_analysis_with_invalid_code_validation()

    print("\n3. Testing AI analysis with no code changes (backward compatibility)...")
    test_ai_analysis_with_no_code_changes()

    print("\nAll integration tests completed successfully!")
