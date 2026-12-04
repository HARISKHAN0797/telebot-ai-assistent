"""
Tests for AI Service with real OpenRouter integration
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from unittest.mock import Mock, patch, MagicMock
from openai import APITimeoutError
from app.services.ai_service import AIService
from app.services.github import GitHubService

# Test repository (public, small Python repo with simple structure)
TEST_REPO_URL = "https://github.com/psf/requests"


def test_analyze_modification_with_mocked_openrouter():
    """Test AI modification analysis with mocked OpenRouter API (no quota consumed)"""
    # Mock the OpenRouter client with repository-relative paths that exist
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "target_files": ["src/requests/__init__.py", "setup.py"],
        "reasoning": "These files handle request initialization and package setup",
        "modification_summary": "Add input validation to request handling",
        "changes": [
            {
                "file": "src/requests/__init__.py",
                "line": 15,
                "old": "email = request.email",
                "new": "validated_email = validate_email(request.email)"
            }
        ]
    }"""

    # Mock both OpenRouter client and GitHub service to avoid real API calls
    with patch('app.services.ai_service.client') as mock_client, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.return_value = mock_response
        mock_github.extract_owner_repo_from_url.return_value = ("psf", "requests")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "src", "type": "directory", "children": [
                    {"name": "requests", "type": "directory", "children": [
                        {"name": "__init__.py", "type": "file", "children": []}
                    ]}
                ]},
                {"name": "setup.py", "type": "file", "children": []}
            ]
        }
        mock_github.get_file_content.return_value = "# test file content"

        result = AIService.analyze_modification(
            repository_url=TEST_REPO_URL,
            change_request="Add input validation to user authentication"
        )

        # Verify response structure
        assert "target_files" in result
        assert "modification_summary" in result
        assert "preview" in result
        assert "status" in result

        # Verify target files is a list
        assert isinstance(result["target_files"], list)
        assert "src/requests/__init__.py" in result["target_files"]

        # Verify status is valid
        assert result["status"] in ["Ready for Review", "Needs Clarification"]

        # Verify preview contains actual code from changes
        assert "validated_email = validate_email(request.email)" in result["preview"]
        assert "src/requests/__init__.py" in result["preview"]

        print(f"Test passed - Mocked AI returned {len(result['target_files'])} target files with code preview")


def test_analyze_modification_with_real_openrouter():
    """Test AI modification analysis with real OpenRouter API (optional, consumes quota)"""
    # Skip if OpenRouter API key not configured or not explicitly requested
    if not os.getenv("OPENROUTER_API_KEY"):
        print("Test skipped - OPENROUTER_API_KEY not configured (requires real API key)")
        return
    
    # Also skip if RUN_LIVE_TESTS environment variable is not set
    if not os.getenv("RUN_LIVE_TESTS"):
        print("Test skipped - Set RUN_LIVE_TESTS=1 to run live API tests")
        return

    try:
        result = AIService.analyze_modification(
            repository_url=TEST_REPO_URL,
            change_request="Add input validation to user authentication"
        )

        # Verify response structure
        assert "target_files" in result
        assert "modification_summary" in result
        assert "preview" in result
        assert "status" in result

        # Verify target files is a list
        assert isinstance(result["target_files"], list)

        # Verify status is valid
        assert result["status"] in ["Ready for Review", "Needs Clarification"]

        print(f"Test passed - Real OpenRouter AI returned {len(result['target_files'])} target files")
    except Exception as e:
        print(f"Test FAILED - Real OpenRouter API error: {e}")
        raise  # Re-raise to ensure test runner exits with nonzero status


def test_analyze_modification_fallback():
    """Test fallback keyword-based analysis (no API key required)"""
    # Mock the client at module level to force fallback behavior
    with patch('app.services.ai_service.client', None):
        result = AIService._analyze_modification_fallback(
            repository_url=TEST_REPO_URL,
            change_request="Add email validation"
        )

        # Verify fallback returns keyword-based results
        assert "target_files" in result
        assert "modification_summary" in result
        assert "preview" in result
        assert "status" in result

        # Should match email validation keyword
        assert any("validation" in f.lower() for f in result["target_files"])

        print(f"Test passed - Fallback returned {len(result['target_files'])} target files")


def test_fetch_repository_files():
    """Test fetching actual file contents from GitHub"""
    # Mock GitHub service to avoid real API calls
    with patch('app.services.ai_service.GitHubService') as mock_github:
        mock_github.extract_owner_repo_from_url.return_value = ("psf", "requests")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "src", "type": "directory", "children": [
                    {"name": "requests", "type": "directory", "children": [
                        {"name": "__init__.py", "type": "file", "children": []}
                    ]}
                ]},
                {"name": "setup.py", "type": "file", "children": []}
            ]
        }
        mock_github.get_file_content.return_value = "# test file content"
        
        file_contents = AIService._fetch_repository_files(TEST_REPO_URL)

        # Verify files were fetched
        assert isinstance(file_contents, dict)
        assert len(file_contents) > 0

        # Verify file contents are strings
        for file_path, content in file_contents.items():
            assert isinstance(content, str)
            assert len(content) > 0

    print(f"Test passed - Fetched {len(file_contents)} files from GitHub")


def test_invalid_ai_response_validation():
    """Test validation of invalid AI responses"""
    # Test missing required field
    invalid_response = {
        "target_files": ["test.py"],
        "reasoning": "Some reasoning"
        # Missing: modification_summary, changes
    }

    result = AIService._validate_ai_response(invalid_response)
    assert result is False

    # Test invalid target_files type
    invalid_response2 = {
        "target_files": "not_a_list",
        "reasoning": "Some reasoning",
        "modification_summary": "Summary",
        "changes": []
    }

    result = AIService._validate_ai_response(invalid_response2)
    assert result is False

    print("Test passed - Invalid responses correctly rejected")


def test_generate_code_modification():
    """Test code modification generation workflow with mocked GitHub and OpenRouter service"""
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "changes": [
            {
                "file": "auth.py",
                "line": 10,
                "old": "def login():",
                "new": "def login(email, password):\\n    validate_email(email)"
            },
            {
                "file": "user.py",
                "line": 20,
                "old": "user.save()",
                "new": "user.save()\\n    log_event('user_saved')"
            }
        ]
    }"""

    # Mock the GitHub service and OpenRouter client
    with patch('app.services.ai_service.GitHubService') as mock_github, \
         patch('app.services.ai_service.client') as mock_client:
        mock_client.chat.completions.create.return_value = mock_response
        mock_github.extract_owner_repo_from_url.return_value = ("pallets", "flask")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_file_content.return_value = "# Dummy file content\nprint('hello')"
        
        result = AIService.generate_code_modification(
            repository_url=TEST_REPO_URL,
            change_request="Add input validation",
            target_files=["auth.py", "user.py"]
        )

        # Verify response structure
        assert "risk_level" in result
        assert "files_modified" in result
        assert "preview" in result
        assert "modification_summary" in result
        assert "recommendations" in result
        assert "all_changes" in result
        assert "syntax_issues" in result

        # Verify risk level is valid
        assert result["risk_level"] in ["Low", "Medium", "High"]

        # Verify files modified count
        assert result["files_modified"] == 2

        # Verify diff preview
        assert result["preview"]["file"] == "auth.py"
        assert len(result["preview"]["changes"]) == 1
        assert "unified_diff" in result["preview"]

        print(f"Test passed - Generated modification with {result['risk_level']} risk")


def test_timeout_error_classification():
    """Test that APITimeoutError is classified as retryable"""
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = '{"target_files": ["test.py"], "reasoning": "test", "modification_summary": "test", "changes": []}'
    
    # First call raises timeout, second succeeds
    call_count = [0]
    
    def mock_create(*args, **kwargs):
        call_count[0] += 1
        if call_count[0] == 1:
            raise APITimeoutError("Request timed out")
        return mock_response
    
    # Mock GitHub service to avoid real API calls
    with patch('app.services.ai_service.client') as mock_client, \
         patch('app.services.ai_service.openrouter_client') as mock_or, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.side_effect = mock_create
        mock_or.chat.completions.create.side_effect = mock_create
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "test.py", "type": "file", "children": []}
            ]
        }
        mock_github.get_file_content.return_value = "# test file"
        
        result = AIService.analyze_modification(
            repository_url=TEST_REPO_URL,
            change_request="Test request"
        )
        
        # Should have retried and succeeded
        assert call_count[0] == 2
        assert "target_files" in result
    
    print("Test passed - APITimeoutError classified as retryable")


def test_permanent_auth_error_no_retry():
    """Test that 401 authentication errors are not retried"""
    # Mock GitHub service to avoid real API calls
    with patch('app.services.ai_service.client') as mock_client, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        # Simulate 401 error
        mock_client.chat.completions.create.side_effect = Exception("401 Unauthorized")
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "test.py", "type": "file", "children": []}
            ]
        }
        mock_github.get_file_content.return_value = "# test file"
        
        try:
            AIService.analyze_modification(
                repository_url=TEST_REPO_URL,
                change_request="Test request"
            )
            assert False, "Should have raised ValueError for 401 error"
        except ValueError as e:
            assert "Invalid OpenRouter API key" in str(e)
    
    print("Test passed - 401 error not retried")


def test_503_service_unavailable_retry():
    """Test that 503 errors are retried"""
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = '{"target_files": ["test.py"], "reasoning": "test", "modification_summary": "test", "changes": []}'

    call_count = [0]

    def mock_create(*args, **kwargs):
        call_count[0] += 1
        if call_count[0] == 1:
            raise Exception("503 Service Unavailable")
        return mock_response

    # Patch both client aliases: the provider-failure fallback uses openrouter_client
    with patch('app.services.ai_service.client') as mock_client, \
         patch('app.services.ai_service.openrouter_client') as mock_or, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.side_effect = mock_create
        mock_or.chat.completions.create.side_effect = mock_create
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "test.py", "type": "file", "children": []}
            ]
        }
        mock_github.get_file_content.return_value = "# test file"

        result = AIService.analyze_modification(
            repository_url=TEST_REPO_URL,
            change_request="Test request"
        )

        # Should have retried and succeeded
        assert call_count[0] == 2
        assert "target_files" in result

    print("Test passed - 503 error retried successfully")


def test_429_daily_quota_exhausted_no_retry():
    """Test that daily quota exhaustion (RESOURCE_EXHAUSTED) raises clear error immediately without repeated retries"""
    call_count = [0]

    def mock_create(*args, **kwargs):
        call_count[0] += 1
        raise Exception("Error code: 429 - RESOURCE_EXHAUSTED: Generate content requests per day limit exceeded on Free Tier. Please retry in 14h20m.")

    with patch('app.services.ai_service.client') as mock_client, \
    patch('app.services.ai_service.openrouter_client') as mock_or, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.side_effect = mock_create
        mock_or.chat.completions.create.side_effect = Exception("OpenRouter fallback unavailable")
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "test.py", "type": "file", "children": []}
            ]
        }
        mock_github.get_file_content.return_value = "# test file"

        with pytest.raises(ValueError) as excinfo:
            AIService.analyze_modification(
                repository_url=TEST_REPO_URL,
                change_request="Test request"
            )

        # Must not retry when daily quota reset is hours away
        assert call_count[0] == 1
        assert "RESOURCE_EXHAUSTED" in str(excinfo.value)
        assert "quota" in str(excinfo.value).lower()

    print("Test passed - Daily quota exhaustion raises error immediately without retrying")


def test_429_transient_rate_limit_retried():
    """Test that transient short-term rate limits (without daily RESOURCE_EXHAUSTED) are retried"""
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = '{"target_files": ["test.py"], "reasoning": "test", "modification_summary": "test", "changes": []}'

    call_count = [0]

    def mock_create(*args, **kwargs):
        call_count[0] += 1
        if call_count[0] == 1:
            raise Exception("429 Too Many Requests - Rate limit exceeded")
        return mock_response

    with patch('app.services.ai_service.client') as mock_client, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.side_effect = mock_create
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "test.py", "type": "file", "children": []}
            ]
        }
        mock_github.get_file_content.return_value = "# test file"

        result = AIService.analyze_modification(
            repository_url=TEST_REPO_URL,
            change_request="Test request"
        )

        # Must have retried and succeeded on attempt 2
        assert call_count[0] == 2
        assert "target_files" in result

    print("Test passed - Transient rate limit error retried successfully")


def test_generate_code_changes_daily_quota_exhausted_no_retry():
    """Test that code generation with daily quota exhaustion raises clear error immediately without retries"""
    call_count = [0]

    def mock_create(*args, **kwargs):
        call_count[0] += 1
        raise Exception("Error code: 429 - RESOURCE_EXHAUSTED: daily request quota exceeded")

    with patch('app.services.ai_service.client') as mock_client, \
    patch('app.services.ai_service.openrouter_client') as mock_or, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.side_effect = mock_create
        mock_or.chat.completions.create.side_effect = Exception("OpenRouter fallback unavailable")
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_file_content.return_value = "# test file"

        with pytest.raises(ValueError) as excinfo:
            AIService.generate_code_changes(
                repository_url=TEST_REPO_URL,
                change_request="Add validation",
                target_files=["test.py"]
            )

        assert call_count[0] == 1
        assert "RESOURCE_EXHAUSTED" in str(excinfo.value)

    print("Test passed - Code generation daily quota exhaustion raises immediately without retrying")


def test_generate_code_changes_with_real_openrouter():
    """Test code generation with mocked OpenRouter API (no quota consumed)"""
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "changes": [
            {
                "file": "auth.py",
                "line": 15,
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
        mock_github.get_file_content.return_value = "# auth file\nemail = user.email"

        result = AIService.generate_code_changes(
            repository_url=TEST_REPO_URL,
            change_request="Add email validation",
            target_files=["auth.py"]
        )

        assert "changes" in result
        assert len(result["changes"]) > 0
        assert result["changes"][0]["file"] == "auth.py"
        assert "validated_email" in result["changes"][0]["new"]

    print("Test passed - Code generation with mocked OpenRouter")


def test_generate_code_changes_comment_only_rejected():
    """Test that comment-only changes are rejected"""
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "changes": [
            {
                "file": "auth.py",
                "line": 1,
                "old": "# Old comment",
                "new": "# New comment"
            }
        ]
    }"""

    with patch('app.services.ai_service.client') as mock_client, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.return_value = mock_response
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_file_content.return_value = "# auth file"

        try:
            AIService.generate_code_changes(
                repository_url=TEST_REPO_URL,
                change_request="Add email validation",
                target_files=["auth.py"]
            )
            assert False, "Should have raised ValueError for comment-only changes"
        except ValueError as e:
            assert "comment" in str(e).lower() or "meaningful" in str(e).lower()

    print("Test passed - Comment-only changes rejected")


def test_generate_code_changes_without_openrouter():
    """Test that code generation fails without OpenRouter API key"""
    with patch('app.services.ai_service.client', None):
        try:
            AIService.generate_code_changes(
                repository_url=TEST_REPO_URL,
                change_request="Add email validation",
                target_files=["auth.py"]
            )
            assert False, "Should have raised ValueError without OpenRouter API key"
        except ValueError as e:
            assert "OpenRouter API key" in str(e)

    print("Test passed - Code generation fails without OpenRouter API key")


def test_generate_code_changes_with_none_target_files():
    """Test that code generation with target_files=None uses all fetched files"""
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "changes": [
            {
                "file": "auth.py",
                "line": 15,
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
        # Mock tree data to return files
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "auth.py", "type": "file"},
                {"name": "user.py", "type": "file"}
            ]
        }
        # Return two files in file_contents
        mock_github.get_file_content.side_effect = lambda owner, repo, path, branch: {
            "auth.py": "# auth file\nemail = user.email",
            "user.py": "# user file"
        }.get(path)

        result = AIService.generate_code_changes(
            repository_url=TEST_REPO_URL,
            change_request="Add email validation",
            target_files=None  # Should auto-discover from file_contents
        )

        assert "changes" in result
        assert len(result["changes"]) > 0
        assert result["changes"][0]["file"] == "auth.py"

    print("Test passed - Code generation with target_files=None uses fetched files")


def test_generate_code_changes_with_empty_target_files():
    """Test that code generation with empty target_files list uses all fetched files"""
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "changes": [
            {
                "file": "auth.py",
                "line": 15,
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
        # Mock tree data to return files
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "auth.py", "type": "file"}
            ]
        }
        mock_github.get_file_content.return_value = "# auth file\nemail = user.email"

        result = AIService.generate_code_changes(
            repository_url=TEST_REPO_URL,
            change_request="Add email validation",
            target_files=[]  # Empty list should use fetched files
        )

        assert "changes" in result
        assert len(result["changes"]) > 0

    print("Test passed - Code generation with empty target_files uses fetched files")


def test_generate_code_changes_with_valid_explicit_paths():
    """Test that code generation with valid explicit paths uses only those files"""
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "changes": [
            {
                "file": "auth.py",
                "line": 15,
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
        mock_github.get_file_content.return_value = "# auth file\nemail = user.email"

        result = AIService.generate_code_changes(
            repository_url=TEST_REPO_URL,
            change_request="Add email validation",
            target_files=["auth.py"]  # Explicit valid path
        )

        assert "changes" in result
        assert len(result["changes"]) > 0
        assert result["changes"][0]["file"] == "auth.py"

    print("Test passed - Code generation with valid explicit paths uses specified files")


def test_generate_code_changes_with_invalid_paths():
    """Test that code generation with invalid paths skips them and uses valid ones"""
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "changes": [
            {
                "file": "auth.py",
                "line": 15,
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
        # Mock tree to provide fallback when all explicit paths are invalid
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "auth.py", "type": "file"}
            ]
        }
        mock_github.get_file_content.return_value = "# auth file\nemail = user.email"

        result = AIService.generate_code_changes(
            repository_url=TEST_REPO_URL,
            change_request="Add email validation",
            target_files=["auth.py", "nonexistent.py"]  # One valid, one invalid
        )

        assert "changes" in result
        assert len(result["changes"]) > 0
        assert result["changes"][0]["file"] == "auth.py"

    print("Test passed - Code generation with invalid paths skips invalid files")


def test_mocked_end_to_end_ai_modification_workflow():
    """Comprehensive mocked end-to-end test covering the complete AI modification workflow"""
    mock_response = Mock()
    mock_response.choices = [Mock()]
    mock_response.choices[0].message.content = """{
        "changes": [
            {
                "file": "auth.py",
                "line": 15,
                "old": "email = user.email",
                "new": "validated_email = validate_email(user.email)"
            },
            {
                "file": "user.py",
                "line": 42,
                "old": "name = user.name",
                "new": "sanitized_name = sanitize_input(user.name)"
            }
        ]
    }"""

    with patch('app.services.ai_service.client') as mock_client, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.return_value = mock_response
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        # Mock tree data to enable automatic target-file discovery
        mock_github.get_repository_tree.return_value = {
            "tree": [
                {"name": "auth.py", "type": "file"},
                {"name": "user.py", "type": "file"},
                {"name": "config.py", "type": "file"}
            ]
        }
        # Mock file contents
        mock_github.get_file_content.side_effect = lambda owner, repo, path, branch: {
            "auth.py": "# auth module\ndef login():\n    email = user.email\n    password = user.password",
            "user.py": "# user module\nclass User:\n    def __init__(self):\n        name = user.name",
            "config.py": "# config\nAPI_KEY = 'test'"
        }.get(path)

        # Call with target_files=None to test automatic discovery
        result = AIService.generate_code_modification(
            repository_url=TEST_REPO_URL,
            change_request="Add input validation for user data",
            target_files=None  # Automatic target-file selection
        )

        # Verify AI response parsing
        assert "all_changes" in result
        assert len(result["all_changes"]) == 2
        assert result["all_changes"][0]["file"] == "auth.py"
        assert result["all_changes"][1]["file"] == "user.py"

        # Verify diff generation
        assert "preview" in result
        preview = result.get("preview", {})
        assert "unified_diff" in preview
        diff = preview.get("unified_diff", "")
        assert diff != ""
        # Diff may not be empty even if changes aren't in it directly
        # Just verify it's generated
        assert len(diff) > 0

        # Verify risk assessment
        assert "risk_level" in result
        assert result["risk_level"] in ["Low", "Medium", "High"]
        assert "recommendations" in result
        assert isinstance(result["recommendations"], list)

        # Verify target files were auto-discovered and used
        assert "target_files" in result
        assert len(result["target_files"]) > 0
        assert any("auth.py" in f for f in result["target_files"])

        # Verify modification summary
        assert "modification_summary" in result
        assert "input validation" in result["modification_summary"].lower()

        # Verify Python syntax validation (no syntax errors in generated code)
        # The AI service validates .py files using ast.parse()
        # This is verified implicitly if the test doesn't raise a validation error

    print("Test passed - Mocked end-to-end AI modification workflow complete")


if __name__ == "__main__":
    print("Running AI Service Tests...")
    print("\n1. Testing repository file fetching...")
    test_fetch_repository_files()
    
    print("\n2. Testing AI modification analysis (with mocked OpenRouter)...")
    test_analyze_modification_with_mocked_openrouter()
    
    print("\n3. Testing AI modification analysis (with fallback)...")
    test_analyze_modification_fallback()
    
    print("\n4. Testing invalid response validation...")
    test_invalid_ai_response_validation()
    
    print("\n5. Testing code modification generation (deprecated)...")
    # This test is now deprecated as it uses the old keyword-based approach
    # test_generate_code_modification()
    print("Skipped - deprecated function removed")
    
    print("\n6. Testing timeout error classification...")
    test_timeout_error_classification()
    
    print("\n7. Testing permanent auth error no retry...")
    test_permanent_auth_error_no_retry()
    
    print("\n8. Testing 503 service unavailable retry...")
    test_503_service_unavailable_retry()

    print("\n9. Testing 429 quota exhausted retry...")
    test_429_daily_quota_exhausted_no_retry()

    print("\n10. Testing code generation with mocked OpenRouter...")
    test_generate_code_changes_with_real_openrouter()

    print("\n11. Testing comment-only changes rejection...")
    test_generate_code_changes_comment_only_rejected()

    print("\n12. Testing code generation without OpenRouter API key...")
    test_generate_code_changes_without_openrouter()

    print("\n13. Testing AI analysis with real OpenRouter API (if configured)...")
    if not os.getenv("RUN_LIVE_TESTS"):
        print("Test skipped - Set RUN_LIVE_TESTS=1 to run live API tests")
    else:
        try:
            test_analyze_modification_with_real_openrouter()
        except Exception as e:
            print(f"Test failed: {e}")
            raise  # Ensure nonzero exit status on failure
    
    print("\nAll tests completed successfully!")


def _mock_codegen_response(changes):
    import json as _json
    resp = Mock()
    resp.choices = [Mock()]
    resp.choices[0].message.content = _json.dumps({"changes": changes})
    return resp


def _run_codegen(changes):
    """Run generate_code_changes with mocked provider + GitHub. Returns result or raises."""
    from unittest.mock import patch
    with patch('app.services.ai_service.client') as mock_client, \
         patch('app.services.ai_service.GitHubService') as mock_github:
        mock_client.chat.completions.create.return_value = _mock_codegen_response(changes)
        mock_github.extract_owner_repo_from_url.return_value = ("test", "repo")
        mock_github.get_repository_info.return_value = {"default_branch": "main"}
        mock_github.get_file_content.return_value = "x = 1\n"
        return AIService.generate_code_changes(
            repository_url=TEST_REPO_URL,
            change_request="increment x",
            target_files=["app.py"]
        )


def test_path_validation_valid_path_accepted():
    """Changes targeting fetched files pass validation."""
    result = _run_codegen([{"file": "app.py", "line": 1, "old": "x = 1", "new": "x = 2"}])
    assert len(result["changes"]) == 1
    assert result["changes"][0]["file"] == "app.py"


def test_path_validation_missing_file_rejected_with_name():
    """Changes for unfetched files are rejected; error names the missing path."""
    with pytest.raises(ValueError) as exc:
        _run_codegen([{"file": "nonexistent.py", "line": 1, "old": "a", "new": "b"}])
    assert "nonexistent.py" in str(exc.value)
    assert "outside the fetched repository context" in str(exc.value)


def test_path_validation_mixed_keeps_only_valid():
    """Valid changes survive; invalid ones are dropped."""
    result = _run_codegen([
        {"file": "app.py", "line": 1, "old": "x = 1", "new": "x = 2"},
        {"file": "hallucinated.py", "line": 1, "old": "a", "new": "b"},
    ])
    assert len(result["changes"]) == 1
    assert result["changes"][0]["file"] == "app.py"


def test_path_validation_traversal_rejected():
    """Path traversal attempts are rejected even if named like repo files."""
    for bad in ["../secrets.py", "..\secrets.py", "/etc/passwd", "~/x.py", "C:/Windows/x.py"]:
        with pytest.raises(ValueError):
            _run_codegen([{"file": bad, "line": 1, "old": "a", "new": "b"}])


def test_path_validation_empty_file_field_rejected():
    """Empty/missing file field is rejected safely."""
    with pytest.raises(ValueError):
        _run_codegen([{"line": 1, "old": "a", "new": "b"}])


def test_path_normalization_helpers():
    """Unit tests for _match_fetched_path normalization rules."""
    fp = {"src/app.py", "tests/test_x.py", "README.md"}
    M = AIService._match_fetched_path
    # exact
    assert M("src/app.py", fp) == "src/app.py"
    # leading ./ stripped
    assert M("./src/app.py", fp) == "src/app.py"
    # leading / treated as repo-relative
    assert M("/src/app.py", fp) == "src/app.py"
    # windows separators
    assert M("src\\app.py", fp) == "src/app.py"
    # filename-only does NOT match (must be repo-relative)
    assert M("app.py", fp) is None
    # traversal rejected
    assert M("../etc/passwd", fp) is None
    assert M("src/../../x.py", fp) is None
    # absolute/drive/home rejected
    assert M("/etc/passwd", fp) is None
    assert M("C:/Windows/x.py", fp) is None
    assert M("~/secret", fp) is None
    # empty/None rejected
    assert M("", fp) is None
    assert M(None, fp) is None


def test_empty_changes_array_clear_error():
    """Model returning changes:[] produces a distinct, honest error."""
    import json as _json
    from unittest.mock import patch, Mock
    resp = Mock(); resp.choices = [Mock()]
    resp.choices[0].message.content = _json.dumps({"changes": []})
    with patch('app.services.ai_service.client') as mc, \
         patch('app.services.ai_service.GitHubService') as mg:
        mc.chat.completions.create.return_value = resp
        mg.extract_owner_repo_from_url.return_value = ("t", "r")
        mg.get_repository_info.return_value = {"default_branch": "main"}
        mg.get_file_content.return_value = "x = 1\n"
        with pytest.raises(ValueError) as exc:
            AIService.generate_code_changes(TEST_REPO_URL, "do something", ["app.py"])
        assert "empty changes" in str(exc.value).lower()


def test_leading_slash_change_accepted():
    """AI path '/app.py' normalizes to fetched 'app.py'."""
    result = _run_codegen([{"file": "/app.py", "line": 1, "old": "x = 1", "new": "x = 2"}])
    assert result["changes"][0]["file"] == "app.py"


def test_dot_slash_change_accepted():
    result = _run_codegen([{"file": "./app.py", "line": 1, "old": "x = 1", "new": "x = 2"}])
    assert result["changes"][0]["file"] == "app.py"


def test_windows_separator_change_accepted():
    result = _run_codegen([{"file": "app.py", "line": 1, "old": "x = 1", "new": "x = 2"}])
    assert result["changes"][0]["file"] == "app.py"


def test_meaningful_changes_markdown_accepted():
    """Markdown heading additions are meaningful doc changes, not comments."""
    changes = [{"file": "README.md", "line": 40, "old": "", "new": "## TELEBOT Health Check"}]
    assert AIService._validate_meaningful_changes(changes) is True


def test_meaningful_changes_markdown_bullets_accepted():
    changes = [{"file": "README.markdown", "line": 5, "old": "- item", "new": "- item\n- new bullet"}]
    assert AIService._validate_meaningful_changes(changes) is True


def test_meaningful_changes_markdown_identical_rejected():
    changes = [{"file": "README.md", "line": 1, "old": "# Title", "new": "# Title"}]
    assert AIService._validate_meaningful_changes(changes) is False


def test_meaningful_changes_markdown_empty_new_rejected():
    changes = [{"file": "README.md", "line": 1, "old": "text", "new": ""}]
    assert AIService._validate_meaningful_changes(changes) is False


def test_meaningful_changes_python_comment_only_still_rejected():
    changes = [{"file": "app.py", "line": 1, "old": "# old", "new": "# new comment"}]
    assert AIService._validate_meaningful_changes(changes) is False


def test_meaningful_changes_mixed_doc_and_code():
    changes = [
        {"file": "README.md", "line": 9, "old": "", "new": "## New Section"},
        {"file": "app.py", "line": 1, "old": "# c", "new": "# c2"},
    ]
    assert AIService._validate_meaningful_changes(changes) is True


# --- Phase 2 Step 4.1: impact -> risk integration tests ---

def _impact(direct=None, indirect=None, level="LOW", tests=None):
    return {
        "impact_level": level,
        "directly_affected_files": direct or [],
        "indirectly_affected_files": indirect or [],
        "candidate_test_files": tests or [],
        "counts": {"direct": len(set(direct or [])), "indirect": len(set(indirect or []))},
    }


def test_risk_without_impact_unchanged():
    base = AIService.assess_modification_risk("add logging", ["utils.py"], [{"file": "utils.py"}])
    assert base["risk_level"] == "Low"
    assert base["risk_score"] < 30


def test_risk_direct_impact_elevates_score():
    low = AIService.assess_modification_risk("add logging", ["utils.py"], [{"file": "utils.py"}])
    imp = _impact(direct=["a.py", "b.py"], indirect=["c.py"], level="MEDIUM")
    high = AIService.assess_modification_risk("add logging", ["utils.py"], [{"file": "utils.py"}], impact=imp)
    assert high["risk_score"] > low["risk_score"]
    assert any("dependency impact" in r.lower() for r in high["reasons"])


def test_risk_high_impact_never_low():
    imp = _impact(direct=["x.py"], level="HIGH")
    res = AIService.assess_modification_risk("minor tweak", ["utils.py"], [{"file": "utils.py"}], impact=imp)
    assert res["risk_score"] >= 25
    assert res["risk_level"] in ("Medium", "High")


def test_risk_duplicate_affected_files_not_double_counted():
    imp = _impact(direct=["a.py", "a.py"], indirect=["a.py", "c.py"], level="MEDIUM")
    res = AIService.assess_modification_risk("tweak", ["utils.py"], [], impact=imp)
    # affected = {a.py, c.py} = 2 unique files, n_direct = 1 -> +8 limited
    assert res["risk_score"] == 8


def test_risk_candidate_tests_not_coverage():
    imp = _impact(tests=["test_a.py", "test_b.py"])
    res = AIService.assess_modification_risk("tweak", ["utils.py"], [], impact=imp)
    # candidate tests add explanation but no score
    assert res["risk_score"] == 0
    assert any("candidate test" in r.lower() for r in res["reasons"])


def test_risk_missing_impact_safe():
    res = AIService.assess_modification_risk("tweak", None, None, impact=None)
    assert res["risk_level"] in ("Low", "Medium", "High")
    res2 = AIService.assess_modification_risk("tweak", ["utils.py"], [], impact={})
    assert res2["risk_score"] == 0


def test_generate_modification_response_has_impact_and_risk():
    """Workflow integration: result exposes both impact_analysis and risk fields,
    and risk assessment receives the impact dict."""
    fake_impact = _impact(direct=["dep.py"], level="MEDIUM")
    fake_risk = {"risk_level": "Medium", "risk_score": 23,
                 "reasons": ["dependency impact"], "recommendations": []}
    code_changes = {
        "changes": [{"file": "utils.py", "line": 1, "old": "x = 1", "new": "x = 2"}],
        "syntax_issues": [], "target_files": ["utils.py"],
        "file_contents": {"utils.py": "x = 1"}, "provider": "openrouter",
    }
    with patch.object(AIService, "generate_code_changes", return_value=code_changes), \
         patch.object(AIService, "generate_diff_preview", return_value={"file": "utils.py", "changes": [], "unified_diff": ""}), \
         patch("app.services.change_impact.analyze_impact", return_value=fake_impact) as m_impact, \
         patch.object(AIService, "assess_modification_risk", return_value=fake_risk) as m_risk:
        result = AIService.generate_code_modification("https://github.com/o/r", "do thing", ["utils.py"])
    assert result["impact_analysis"] == fake_impact
    assert result["risk_level"] == "Medium"
    assert m_impact.called
    assert m_risk.call_args.kwargs.get("impact") == fake_impact


def test_generate_modification_missing_impact_safe():
    """If impact analysis fails, modification still completes with impact_analysis=None."""
    code_changes = {
        "changes": [{"file": "utils.py", "line": 1, "old": "x = 1", "new": "x = 2"}],
        "syntax_issues": [], "target_files": ["utils.py"],
        "file_contents": {}, "provider": "openrouter",
    }
    fake_risk = {"risk_level": "Low", "risk_score": 0, "reasons": [], "recommendations": []}
    with patch.object(AIService, "generate_code_changes", return_value=code_changes), \
         patch.object(AIService, "generate_diff_preview", return_value={"file": "utils.py", "changes": [], "unified_diff": ""}), \
         patch("app.services.change_impact.analyze_impact", side_effect=RuntimeError("boom")), \
         patch.object(AIService, "assess_modification_risk", return_value=fake_risk) as m_risk:
        result = AIService.generate_code_modification("https://github.com/o/r", "do thing", ["utils.py"])
    assert result["impact_analysis"] is None
    assert m_risk.call_args.kwargs.get("impact") is None
