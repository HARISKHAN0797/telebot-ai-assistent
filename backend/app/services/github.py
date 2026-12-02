import base64
import time
"""
GitHub API service for fetching repository information
"""

import requests
import re
import logging
import os
import contextvars
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Get GitHub token from environment
GITHUB_TOKEN = os.getenv("GITHUB_TOKEN")

# Per-request GitHub user access token (set by middleware from the
# TELEBOT session's GitHub App credential). When present it takes
# precedence over the deployment GITHUB_TOKEN so a user's private
# repositories are accessed with THEIR token, never the server's.
#
# ContextVar values:
#   None      -> no request context (services, Telegram, tests): env fallback OK
#   str token -> explicit request token: use it
#   False     -> request context, no user credential: stay anonymous so the
#                deployment GITHUB_TOKEN cannot read private repositories
_request_access_token: contextvars.ContextVar = contextvars.ContextVar(
    "github_request_access_token", default=None
)


def set_request_access_token(token):
    """Set the GitHub access token for the current request context."""
    return _request_access_token.set(token)


def reset_request_access_token(token):
    """Reset the request-scoped GitHub access token."""
    _request_access_token.reset(token)

if GITHUB_TOKEN:
    logger.info("GitHub token found - using authenticated requests")
else:
    logger.info("No GitHub token found - using public requests (rate limited)")


class GitHubService:
    """Service for interacting with GitHub API"""

    BASE_URL = "https://api.github.com"

    @staticmethod
    def _get_headers() -> dict:
        """
        Get headers for GitHub API requests

        Returns:
            Dictionary with headers including Authorization if token is available
        """
        headers = {
            "Accept": "application/vnd.github+json"
        }

        # Token priority:
        #   1. Per-request GitHub App user token (session credential)
        #   2. False sentinel -> anonymous (public read endpoints without
        #      a credential: the deployment token must NOT be used, or it
        #      could read private repositories belonging to its owner)
        #   3. env GITHUB_TOKEN -> non-request contexts only (services,
        #      Telegram bot, tests)
        req_token = _request_access_token.get()
        if req_token is False:
            token = None
        elif req_token:
            token = req_token
        else:
            token = GITHUB_TOKEN
        if token:
            headers["Authorization"] = f"Bearer {token}"

        return headers
    
    @staticmethod
    def _api_get(url: str, params: dict = None, timeout=(5, 5)):
        """GET with auth headers; on 401 from a per-user token, retry once
        anonymously (public reads only - callers decide sensitivity)."""
        response = requests.get(url, params=params, headers=GitHubService._get_headers(), timeout=timeout)
        req_token = _request_access_token.get()
        if response.status_code == 401 and req_token:
            anon_headers = GitHubService._get_headers()
            anon_headers.pop("Authorization", None)
            anon_response = requests.get(url, params=params, headers=anon_headers, timeout=timeout)
            # Anonymous retry only helps public reads. If it also fails
            # (e.g. private repo -> 404), surface the ORIGINAL 401 so the
            # caller reports an auth/expiry problem, not "repo not found".
            if anon_response.status_code < 400:
                return anon_response
        return response

    @staticmethod
    def extract_owner_repo_from_url(repo_url: str) -> tuple[str, str]:
        """
        Extract owner and repository name from GitHub URL
        
        Args:
            repo_url: GitHub repository URL
            
        Returns:
            Tuple of (owner, repo_name)
            
        Raises:
            ValueError: If URL format is invalid
        """
        # Remove trailing slash
        repo_url = repo_url.rstrip('/')

        # Strict validation: only http(s) URLs actually hosted on github.com.
        # Prevents bypasses like "https://evil.com/github.com/a/b" which the
        # old unanchored regex accepted.
        from urllib.parse import urlparse

        if not repo_url:
            raise ValueError("Invalid GitHub repository URL format")

        try:
            parsed = urlparse(repo_url)
        except Exception:
            raise ValueError("Invalid GitHub repository URL format")

        if parsed.scheme not in ("https", "http"):
            raise ValueError("Invalid GitHub repository URL format")

        # Reject embedded credentials (user@host) to avoid token confusion
        if parsed.username or parsed.password or "@" in parsed.netloc:
            raise ValueError("Invalid GitHub repository URL format")

        if (parsed.hostname or "").lower() not in ("github.com", "www.github.com"):
            raise ValueError("Invalid GitHub repository URL format")

        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) < 2:
            raise ValueError("Invalid GitHub repository URL format")

        owner = parts[0]
        repo_name = parts[1]

        # Remove .git extension if present
        repo_name = repo_name.replace('.git', '')

        if not owner or not repo_name or owner in (".", "..") or repo_name in (".", ".."):
            raise ValueError("Invalid GitHub repository URL format")

        return owner, repo_name
    
    @staticmethod
    def get_repository_info(owner: str, repo: str) -> dict:
        """
        Fetch repository information from GitHub API

        Args:
            owner: Repository owner
            repo: Repository name

        Returns:
            Dictionary with repository information

        Raises:
            requests.RequestException: If API call fails
            ValueError: If repository not found or rate limited
        """
        url = f"{GitHubService.BASE_URL}/repos/{owner}/{repo}"

        logger.info(f"Fetching repository info for {owner}/{repo}")

        try:
            # Timeout: 5 seconds for connection, 5 seconds for read
            response = GitHubService._api_get(url, timeout=(5, 5))
        except requests.Timeout:
            logger.error(f"Timeout fetching repository info for {owner}/{repo}")
            raise ValueError("Request timeout - GitHub API did not respond")

        # Check for rate limiting
        if response.status_code == 403:
            rate_limit_remaining = response.headers.get("X-RateLimit-Remaining", "unknown")
            rate_limit_reset = response.headers.get("X-RateLimit-Reset", "unknown")
            logger.error(f"GitHub API rate limit exceeded")
            logger.error(f"Rate limit remaining: {rate_limit_remaining}")
            logger.error(f"Rate limit resets at: {rate_limit_reset}")
            err = ValueError("GitHub API rate limit exceeded. Please try again later.")
            err.status_code = 403
            raise err

        # Check for not found
        if response.status_code == 404:
            logger.error(f"Repository {owner}/{repo} not found")
            err = ValueError(f"Repository {owner}/{repo} not found or does not exist")
            err.status_code = 404
            raise err

        if response.status_code == 401:
            err = ValueError(f"GitHub authentication failed for {owner}/{repo}")
            err.status_code = 401
            raise err
        response.raise_for_status()

        data = response.json()

        logger.info(f"Successfully fetched repository info for {owner}/{repo}")

        return {
            "repository_name": data.get("name"),
            "owner": data.get("owner", {}).get("login"),
            "description": data.get("description"),
            "stars": data.get("stargazers_count", 0),
            "forks": data.get("forks_count", 0),
            "language": data.get("language"),
            "default_branch": data.get("default_branch"),
            "private": bool(data.get("private", False)),
            "topics": data.get("topics", [])
        }
    
    @staticmethod
    def get_repo_access(owner: str, repo: str) -> dict:
        """
        Verify authenticated user's access level + latest commit.

        Returns dict with permissions {pull,push,admin}, default_branch,
        latest_commit_sha, repo visibility. Falls back gracefully for
        anonymous access (permissions all False).
        """
        out = {"owner": owner, "repo": repo, "permissions": {"pull": False, "push": False, "admin": False},
               "default_branch": None, "latest_commit_sha": None, "private": None}
        try:
            info = GitHubService.get_repository_info(owner, repo)
            out["default_branch"] = info.get("default_branch")
            out["private"] = info.get("private")
        except Exception as e:
            logger.warning(f"repo info unavailable for {owner}/{repo}: {e}")
        # permissions come from the raw API response (only present for authed users)
        try:
            resp = GitHubService._api_get(f"{GitHubService.BASE_URL}/repos/{owner}/{repo}", timeout=(5, 5))
            if resp.status_code == 200:
                perms = resp.json().get("permissions") or {}
                out["permissions"] = {k: bool(perms.get(k)) for k in ("pull", "push", "admin")}
        except Exception as e:
            logger.warning(f"permission check failed for {owner}/{repo}: {e}")
        branch = out["default_branch"] or "main"
        try:
            resp = GitHubService._api_get(
                f"{GitHubService.BASE_URL}/repos/{owner}/{repo}/commits",
                params={"per_page": 1, "sha": branch}, timeout=(5, 5))
            if resp.status_code == 200 and resp.json():
                out["latest_commit_sha"] = resp.json()[0].get("sha")
        except Exception as e:
            logger.warning(f"latest commit fetch failed for {owner}/{repo}: {e}")
        return out

    @staticmethod
    def _api_write(method: str, url: str, json_body: dict = None, timeout=(10, 15)):
        """Write request with auth headers. Requires per-session token for private repos."""
        return requests.request(method, url, json=json_body,
                                headers=GitHubService._get_headers(), timeout=timeout)

    @staticmethod
    def create_draft_pr(owner: str, repo: str, branch: str, files: dict,
                       title: str, body: str) -> dict:
        """
        Create a feature branch, commit file contents, open a DRAFT PR.
        files: {path: full_new_content}. Uses Contents API per file.
        Returns {pr_url, pr_number, branch} or raises.
        """
        base = GitHubService.get_repo_access(owner, repo)
        perms = base.get("permissions") or {}
        if not perms.get("push"):
            raise PermissionError("Authenticated user lacks push permission on this repository")
        default_branch = base.get("default_branch") or "main"
        # base sha
        resp = GitHubService._api_get(f"{GitHubService.BASE_URL}/repos/{owner}/{repo}/commits",
                                      params={"per_page": 1, "sha": default_branch})
        if resp.status_code != 200 or not resp.json():
            raise ValueError("Could not resolve base commit")
        base_sha = resp.json()[0]["sha"]
        # create branch
        slug = re.sub(r'[^a-z0-9]+', '-', (title or 'fix').lower())[:30].strip('-')
        branch_name = f"telebot/fix-{slug}-{int(time.time())}"
        r = GitHubService._api_write("POST", f"{GitHubService.BASE_URL}/repos/{owner}/{repo}/git/refs",
                                     {"ref": f"refs/heads/{branch_name}", "sha": base_sha})
        if r.status_code not in (200, 201):
            raise ValueError(f"Branch creation failed: {r.status_code} {r.text[:200]}")
        # commit each file via contents API
        for path, content in files.items():
            safe = path.replace('..', '').lstrip('/')
            # get existing sha if file exists
            existing_sha = None
            g = GitHubService._api_get(f"{GitHubService.BASE_URL}/repos/{owner}/{repo}/contents/{safe}",
                                       params={"ref": branch_name})
            if g.status_code == 200:
                existing_sha = g.json().get("sha")
            payload = {"message": f"telebot: {title}", "content": base64.b64encode(content.encode()).decode(),
                       "branch": branch_name}
            if existing_sha:
                payload["sha"] = existing_sha
            w = GitHubService._api_write("PUT",
                f"{GitHubService.BASE_URL}/repos/{owner}/{repo}/contents/{safe}", payload)
            if w.status_code not in (200, 201):
                raise ValueError(f"File commit failed for {safe}: {w.status_code} {w.text[:200]}")
        # draft PR
        pr = GitHubService._api_write("POST", f"{GitHubService.BASE_URL}/repos/{owner}/{repo}/pulls",
            {"title": title, "head": branch_name, "base": default_branch,
             "body": body, "draft": True})
        if pr.status_code not in (200, 201):
            raise ValueError(f"Draft PR creation failed: {pr.status_code} {pr.text[:300]}")
        data = pr.json()
        return {"pr_url": data.get("html_url"), "pr_number": data.get("number"), "branch": branch_name}

    @staticmethod
    def get_repository_contents(owner: str, repo: str, branch: str = None) -> list[str]:
        """
        Fetch first-level file/folder names from repository

        Args:
            owner: Repository owner
            repo: Repository name
            branch: Branch name (optional, uses default if not provided)

        Returns:
            List of file/folder names

        Raises:
            requests.RequestException: If API call fails
            ValueError: If rate limited or not found
        """
        url = f"{GitHubService.BASE_URL}/repos/{owner}/{repo}/contents"

        params = {}
        if branch:
            params["ref"] = branch

        logger.info(f"Fetching repository contents for {owner}/{repo} (branch: {branch or 'default'})")

        try:
            # Timeout: 5 seconds for connection, 5 seconds for read
            response = GitHubService._api_get(url, params=params, timeout=(5, 5))
        except requests.Timeout:
            logger.error(f"Timeout fetching repository contents for {owner}/{repo}")
            raise ValueError("Request timeout - GitHub API did not respond")

        # Check for rate limiting
        if response.status_code == 403:
            rate_limit_remaining = response.headers.get("X-RateLimit-Remaining", "unknown")
            rate_limit_reset = response.headers.get("X-RateLimit-Reset", "unknown")
            logger.error(f"GitHub API rate limit exceeded")
            logger.error(f"Rate limit remaining: {rate_limit_remaining}")
            logger.error(f"Rate limit resets at: {rate_limit_reset}")
            err = ValueError("GitHub API rate limit exceeded. Please try again later.")
            err.status_code = 403
            raise err

        # Check for not found
        if response.status_code == 404:
            logger.warning(f"Repository contents not found for {owner}/{repo}")
            return []

        response.raise_for_status()

        data = response.json()

        # Extract names from the response
        if isinstance(data, list):
            file_names = [item.get("name") for item in data if item.get("name")]
            logger.info(f"Fetched {len(file_names)} items from repository contents")
            return file_names
        elif isinstance(data, dict) and data.get("name"):
            # Single file response
            logger.info(f"Fetched single file from repository contents")
            return [data.get("name")]

        logger.warning(f"Unexpected response format for repository contents")
        return []
    
    @staticmethod
    def get_file_content(owner: str, repo: str, file_path: str, branch: str = None) -> str:
        """
        Fetch the content of a specific file from the repository

        Args:
            owner: Repository owner
            repo: Repository name
            file_path: Path to the file within the repository
            branch: Branch name (optional, uses default if not provided)

        Returns:
            File content as string

        Raises:
            requests.RequestException: If API call fails
            ValueError: If rate limited, not found, or file is too large
        """
        url = f"{GitHubService.BASE_URL}/repos/{owner}/{repo}/contents/{file_path}"

        params = {}
        if branch:
            params["ref"] = branch

        logger.info(f"Fetching file content for {owner}/{repo}/{file_path} (branch: {branch or 'default'})")

        try:
            # Timeout: 5 seconds for connection, 5 seconds for read
            response = GitHubService._api_get(url, params=params, timeout=(5, 5))
        except requests.Timeout:
            logger.error(f"Timeout fetching file content for {owner}/{repo}/{file_path}")
            raise ValueError("Request timeout - GitHub API did not respond")

        # Check for rate limiting
        if response.status_code == 403:
            rate_limit_remaining = response.headers.get("X-RateLimit-Remaining", "unknown")
            rate_limit_reset = response.headers.get("X-RateLimit-Reset", "unknown")
            logger.error(f"GitHub API rate limit exceeded")
            logger.error(f"Rate limit remaining: {rate_limit_remaining}")
            logger.error(f"Rate limit resets at: {rate_limit_reset}")
            err = ValueError("GitHub API rate limit exceeded. Please try again later.")
            err.status_code = 403
            raise err

        # Check for not found
        if response.status_code == 404:
            logger.error(f"File not found: {owner}/{repo}/{file_path}")
            raise ValueError(f"File not found: {file_path}")

        response.raise_for_status()

        data = response.json()

        # Check if file is too large (> 1MB)
        if data.get("size", 0) > 1024 * 1024:
            logger.warning(f"File too large to fetch: {file_path} (size: {data.get('size')} bytes)")
            raise ValueError(f"File too large to process: {file_path}")

        # Decode base64 content
        if data.get("encoding") == "base64":
            import base64
            import codecs
            content = data.get("content", "")
            decoded = base64.b64decode(content)
            # Handle different encodings
            try:
                file_content = decoded.decode("utf-8")
            except UnicodeDecodeError:
                file_content = decoded.decode("latin-1")
        else:
            # File content is directly available
            file_content = data.get("content", "")

        logger.info(f"Successfully fetched file content for {file_path} ({len(file_content)} characters)")

        return file_content
    
    @staticmethod
    def build_tree_structure(flat_paths: list[str]) -> list[dict]:
        """
        Convert flat file paths into nested tree structure

        Args:
            flat_paths: List of file paths (e.g., ["src/components/Button.jsx", "src/App.js"])

        Returns:
            Nested tree structure

        Example:
            Input: ["src/components/Button.jsx", "src/App.js"]
            Output: [
                {
                    "name": "src",
                    "type": "directory",
                    "children": [
                        {
                            "name": "components",
                            "type": "directory",
                            "children": [
                                {"name": "Button.jsx", "type": "file", "children": []}
                            ]
                        },
                        {"name": "App.js", "type": "file", "children": []}
                    ]
                }
            ]
        """
        tree = {}

        for path in flat_paths:
            if not path:
                continue

            parts = path.split('/')
            current = tree

            for i, part in enumerate(parts):
                if not part:
                    continue

                is_last = i == len(parts) - 1

                if part not in current:
                    if is_last:
                        current[part] = {"name": part, "type": "file", "children": []}
                    else:
                        current[part] = {"name": part, "type": "directory", "children": {}}
                else:
                    # If the part exists but is a file and we need to go deeper, convert to directory
                    if not is_last and current[part]["type"] == "file":
                        current[part]["type"] = "directory"
                        current[part]["children"] = {}

                if is_last:
                    continue

                current = current[part]["children"]

        def dict_to_list(node):
            if isinstance(node, dict):
                result = []
                for key, value in node.items():
                    if isinstance(value, dict):
                        value["name"] = key
                        if "children" in value and isinstance(value["children"], dict):
                            value["children"] = dict_to_list(value["children"])
                        result.append(value)
                return result
            elif isinstance(node, list):
                return node
            return []

        return dict_to_list(tree)

    @staticmethod
    def get_repository_tree(repo_url: str, max_items: int = 200) -> dict:
        """
        Fetch repository file tree structure

        Args:
            repo_url: GitHub repository URL
            max_items: Maximum number of files/folders to fetch (default: 200)

        Returns:
            Dictionary with repository name and tree structure

        Raises:
            ValueError: If URL is invalid or repository not found
            requests.RequestException: If API calls fail
        """
        logger.info(f"Fetching repository tree for: {repo_url}")

        try:
            # Extract owner and repo
            owner, repo = GitHubService.extract_owner_repo_from_url(repo_url)
            logger.info(f"Extracted owner: {owner}, repo: {repo}")

            # Fetch repository info to get default branch
            repo_info = GitHubService.get_repository_info(owner, repo)
            branch = repo_info.get("default_branch")

            # Fetch repository tree using GitHub Git Tree API with recursive=1
            url = f"{GitHubService.BASE_URL}/repos/{owner}/{repo}/git/trees/{branch}?recursive=1"

            logger.info(f"Fetching git tree for {owner}/{repo} (branch: {branch})")

            try:
                # Timeout: 5 seconds for connection, 5 seconds for read
                response = GitHubService._api_get(url, timeout=(5, 5))
            except requests.Timeout:
                logger.error(f"Timeout fetching git tree for {owner}/{repo}")
                raise ValueError("Request timeout - GitHub API did not respond")

            # Check for rate limiting
            if response.status_code == 403:
                rate_limit_remaining = response.headers.get("X-RateLimit-Remaining", "unknown")
                rate_limit_reset = response.headers.get("X-RateLimit-Reset", "unknown")
                logger.error(f"GitHub API rate limit exceeded")
                logger.error(f"Rate limit remaining: {rate_limit_remaining}")
                logger.error(f"Rate limit resets at: {rate_limit_reset}")
                raise ValueError("GitHub API rate limit exceeded. Please try again later.")

            # Check for not found
            if response.status_code == 404:
                logger.error(f"Repository tree not found for {owner}/{repo}")
                raise ValueError(f"Repository {owner}/{repo} not found or does not exist")

            response.raise_for_status()

            data = response.json()

            # Extract file paths from Git Tree API
            flat_paths = []
            if "tree" in data and isinstance(data["tree"], list):
                for item in data["tree"]:
                    path = item.get("path")
                    if path:
                        flat_paths.append(path)
                # Limit to max_items
                flat_paths = flat_paths[:max_items]
                logger.info(f"Fetched {len(flat_paths)} paths from git tree API")
            else:
                flat_paths = []
                logger.warning("No tree data found in response")

            # Build nested tree structure
            logger.info(f"Building tree structure from {len(flat_paths)} paths")
            tree_structure = GitHubService.build_tree_structure(flat_paths)
            logger.info(f"Tree structure built successfully: {len(tree_structure)} root nodes")

            result = {
                "repository_name": repo_info.get("repository_name"),
                "tree": tree_structure
            }

            logger.info(f"Repository tree completed successfully for {owner}/{repo}")

            return result

        except ValueError as e:
            logger.error(f"Value error during repository tree fetch: {str(e)}")
            raise
        except requests.RequestException as e:
            logger.error(f"Request error during repository tree fetch: {str(e)}")
            raise ValueError(f"Failed to fetch repository tree: {str(e)}")
        except Exception as e:
            import traceback
            logger.error(f"Unexpected error during repository tree fetch: {str(e)}")
            logger.error(f"Traceback: {traceback.format_exc()}")
            raise ValueError(f"An unexpected error occurred: {str(e)}")

    @staticmethod
    def analyze_repository(repo_url: str) -> dict:
        """
        Complete repository analysis

        Args:
            repo_url: GitHub repository URL

        Returns:
            Dictionary with complete repository information

        Raises:
            ValueError: If URL is invalid or repository not found
            requests.RequestException: If API calls fail
        """
        logger.info(f"Starting repository analysis for: {repo_url}")

        try:
            # Extract owner and repo
            owner, repo = GitHubService.extract_owner_repo_from_url(repo_url)
            logger.info(f"Extracted owner: {owner}, repo: {repo}")

            # Fetch repository info
            repo_info = GitHubService.get_repository_info(owner, repo)

            # Fetch repository contents
            branch = repo_info.get("default_branch")
            files = GitHubService.get_repository_contents(owner, repo, branch)

            # Build languages list
            language = repo_info.get("language")
            languages = [language] if language else []

            # Simple framework detection based on language and common patterns
            frameworks = []
            if language == "JavaScript":
                frameworks.append("JavaScript")
            elif language == "TypeScript":
                frameworks.append("TypeScript")
            elif language == "Python":
                frameworks.append("Python")

            # Calculate file count
            file_count = len(files)

            # Calculate dependencies count (simplified - just count package files)
            dependencies_count = 0
            for file in files:
                if file in ["package.json", "requirements.txt", "pom.xml", "build.gradle", "Cargo.toml"]:
                    dependencies_count += 1

            # Calculate risk score (simplified - based on stars and forks)
            stars = repo_info.get("stars", 0)
            forks = repo_info.get("forks", 0)
            risk_score = max(0, min(100, (forks / (stars + 1)) * 10))

            # Generate summary
            summary = repo_info.get("description") or f"{owner}/{repo} is a {language or 'software'} repository."

            result = {
                "repository_name": repo_info.get("repository_name"),
                "repository_url": repo_url,
                "languages": languages,
                "frameworks": frameworks,
                "dependencies_count": dependencies_count,
                "file_count": file_count,
                "risk_score": int(risk_score),
                "summary": summary
            }

            logger.info(f"Repository analysis completed successfully for {owner}/{repo}")
            logger.info(f"Languages: {languages}, File count: {file_count}, Risk score: {int(risk_score)}")

            return result

        except ValueError as e:
            logger.error(f"Value error during repository analysis: {str(e)}")
            raise
        except requests.RequestException as e:
            logger.error(f"Request error during repository analysis: {str(e)}")
            raise ValueError(f"Failed to fetch repository data: {str(e)}")
        except Exception as e:
            logger.error(f"Unexpected error during repository analysis: {str(e)}")
            raise ValueError(f"An unexpected error occurred: {str(e)}")
