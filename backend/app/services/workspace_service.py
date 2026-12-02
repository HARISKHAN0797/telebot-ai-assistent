"""
Workspace Management Service for TeleBot
Manages persistent Git working directories per repository
"""

import os
import re
import logging
import hashlib
from typing import Optional, Tuple
from datetime import datetime, timedelta
from git import Repo, GitCommandError
from sqlalchemy.orm import Session
from app.db import database as db_module
from app.db.models import Workspace
from app.services.github import GitHubService

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class WorkspaceService:
    """Service for managing persistent Git workspaces"""

    # Base directory for all workspaces
    WORKSPACES_BASE_DIR = "workspaces"

    @staticmethod
    def _sanitize_url(url: str) -> str:
        """
        Sanitize repository URL for use as directory name

        Args:
            url: Repository URL

        Returns:
            Sanitized directory name
        """
        # Remove protocol
        url = url.replace("https://", "").replace("http://", "").replace("git@", "")
        # Remove .git suffix
        url = url.replace(".git", "")
        # Replace special characters with underscores
        url = re.sub(r'[^a-zA-Z0-9_-]', '_', url)
        return url

    @staticmethod
    def _get_workspace_path(repository_url: str) -> str:
        """
        Get workspace path for a repository

        Args:
            repository_url: Repository URL

        Returns:
            Absolute path to workspace directory
        """
        # Create workspaces base directory if it doesn't exist
        base_dir = os.path.abspath(WorkspaceService.WORKSPACES_BASE_DIR)
        os.makedirs(base_dir, exist_ok=True)

        # Generate unique directory name
        sanitized = WorkspaceService._sanitize_url(repository_url)
        workspace_path = os.path.join(base_dir, sanitized)

        return workspace_path

    @staticmethod
    def _is_github_url(repository_url: str) -> bool:
        """
        Strict check that a URL is an http(s) GitHub URL.

        Unlike a substring check, this verifies the actual host so that
        URLs like "https://evil.com/github.com/a/b" are rejected and the
        GITHUB_TOKEN is never embedded into a non-GitHub clone URL.
        """
        from urllib.parse import urlparse

        try:
            parsed = urlparse(repository_url)
        except Exception:
            return False

        if parsed.scheme not in ("https", "http"):
            return False
        if parsed.username or parsed.password or "@" in parsed.netloc:
            return False
        return (parsed.hostname or "").lower() in ("github.com", "www.github.com")

    @staticmethod
    def _get_auth_url(repository_url: str) -> str:
        """
        Get authenticated URL for Git operations

        Args:
            repository_url: Repository URL

        Returns:
            Authenticated URL with token if available
        """
        import os
        github_token = os.getenv("GITHUB_TOKEN")

        if github_token and WorkspaceService._is_github_url(repository_url):
            # Insert token into URL
            if repository_url.startswith("https://"):
                return repository_url.replace("https://", f"https://{github_token}@", 1)
            elif repository_url.startswith("http://"):
                return repository_url.replace("http://", f"http://{github_token}@", 1)

        return repository_url

    @staticmethod
    def get_or_create_workspace(repository_url: str) -> Tuple[Workspace, Repo]:
        """
        Get existing workspace or create new one

        Args:
            repository_url: Repository URL

        Returns:
            Tuple of (Workspace model, Git Repo object)

        Raises:
            ValueError: If URL is invalid or Git operations fail
        """
        db = db_module.SessionLocal()
        try:
            # Check if workspace exists
            workspace = db.query(Workspace).filter(
                Workspace.repository_url == repository_url
            ).first()

            workspace_path = WorkspaceService._get_workspace_path(repository_url)

            if workspace:
                logger.info(f"Found existing workspace: {workspace_path}")

                # Verify workspace still exists on disk
                if not os.path.exists(workspace_path):
                    logger.warning(f"Workspace directory missing, recreating: {workspace_path}")
                    # Delete from database and recreate
                    db.delete(workspace)
                    db.commit()
                    workspace = None

            if not workspace:
                logger.info(f"Creating new workspace: {workspace_path}")

                # Clone repository
                auth_url = WorkspaceService._get_auth_url(repository_url)

                try:
                    # Shallow clone for speed
                    repo = Repo.clone_from(auth_url, workspace_path, depth=1)
                    # Do not persist credentials in .git/config: reset the
                    # stored remote URL to the clean (token-free) repository URL.
                    try:
                        repo.remotes.origin.set_url(repository_url)
                    except Exception:
                        pass
                    logger.info(f"Repository cloned successfully")
                except GitCommandError as e:
                    logger.error(f"Git clone failed: {e}")
                    raise ValueError(f"Failed to clone repository: {str(e)}")

                # Get default branch
                branch = repo.active_branch.name

                # Create workspace record
                workspace = Workspace(
                    repository_url=repository_url,
                    workspace_path=workspace_path,
                    active_branch=branch,
                    is_locked=False
                )
                db.add(workspace)
                db.commit()
                db.refresh(workspace)
            else:
                # Workspace exists, load Repo object
                repo = Repo(workspace_path)

                # Sync with remote
                try:
                    origin = repo.remotes.origin
                    origin.pull()
                    workspace.last_synced_at = datetime.utcnow()
                    db.commit()
                    # commit() expires attributes; reload before the session
                    # closes so callers get a usable (detached) instance.
                    db.refresh(workspace)
                    logger.info(f"Workspace synced with remote")
                except GitCommandError as e:
                    logger.warning(f"Git pull failed (continuing with local state): {e}")

            return workspace, repo

        except Exception as e:
            db.rollback()
            logger.error(f"Failed to get or create workspace: {e}")
            raise ValueError(f"Failed to get or create workspace: {str(e)}")
        finally:
            db.close()

    @staticmethod
    def acquire_lock(workspace_id: int) -> bool:
        """
        Acquire lock on workspace to prevent concurrent operations

        Args:
            workspace_id: Workspace ID

        Returns:
            True if lock acquired, False if already locked
        """
        db = db_module.SessionLocal()
        try:
            workspace = db.query(Workspace).filter(Workspace.id == workspace_id).first()
            if not workspace:
                return False

            if workspace.is_locked:
                # Check if lock is stale (older than 10 minutes)
                if workspace.locked_at:
                    if datetime.utcnow() - workspace.locked_at > timedelta(minutes=10):
                        # Release stale lock
                        workspace.is_locked = False
                        workspace.locked_at = None
                        db.commit()
                    else:
                        return False
                else:
                    return False

            # Acquire lock
            workspace.is_locked = True
            workspace.locked_at = datetime.utcnow()
            db.commit()
            logger.info(f"Acquired lock on workspace {workspace_id}")
            return True

        except Exception as e:
            db.rollback()
            logger.error(f"Failed to acquire lock: {e}")
            return False
        finally:
            db.close()

    @staticmethod
    def release_lock(workspace_id: int) -> None:
        """
        Release lock on workspace

        Args:
            workspace_id: Workspace ID
        """
        db = db_module.SessionLocal()
        try:
            workspace = db.query(Workspace).filter(Workspace.id == workspace_id).first()
            if workspace:
                workspace.is_locked = False
                workspace.locked_at = None
                db.commit()
                logger.info(f"Released lock on workspace {workspace_id}")
        except Exception as e:
            db.rollback()
            logger.error(f"Failed to release lock: {e}")
        finally:
            db.close()

    @staticmethod
    def delete_workspace(repository_url: str) -> None:
        """
        Delete workspace (for cleanup or testing)

        Args:
            repository_url: Repository URL
        """
        db = db_module.SessionLocal()
        try:
            workspace = db.query(Workspace).filter(
                Workspace.repository_url == repository_url
            ).first()

            if workspace:
                # Delete from disk
                if os.path.exists(workspace.workspace_path):
                    import shutil
                    shutil.rmtree(workspace.workspace_path)
                    logger.info(f"Deleted workspace directory: {workspace.workspace_path}")

                # Delete from database
                db.delete(workspace)
                db.commit()
                logger.info(f"Deleted workspace record: {repository_url}")

        except Exception as e:
            db.rollback()
            logger.error(f"Failed to delete workspace: {e}")
            raise
        finally:
            db.close()
