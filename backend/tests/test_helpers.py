"""
Test adapter for local Git repositories
Allows testing without real GitHub repositories
"""

import os
import tempfile
import shutil
from git import Repo
from typing import Tuple


class LocalTestRepository:
    """
    Helper class to create and manage local Git repositories for testing
    """

    @staticmethod
    def create_test_repository() -> Tuple[str, Repo]:
        """
        Create a temporary local Git repository for testing

        Returns:
            Tuple of (repository_path, Repo object)
        """
        temp_dir = tempfile.mkdtemp(prefix="test_local_repo_")
        repo = Repo.init(temp_dir)

        # Configure git
        repo.config_writer().set_value("user", "name", "Test User").release()
        repo.config_writer().set_value("user", "email", "test@example.com").release()

        # Create initial commit
        test_file = os.path.join(temp_dir, "README.md")
        with open(test_file, "w") as f:
            f.write("# Test Repository\n")
        repo.index.add(["README.md"])
        repo.index.commit("Initial commit")

        return temp_dir, repo

    @staticmethod
    def create_bare_remote() -> Tuple[str, Repo]:
        """
        Create a bare repository for testing push operations

        Returns:
            Tuple of (repository_path, Repo object)
        """
        temp_dir = tempfile.mkdtemp(prefix="test_bare_remote_")
        repo = Repo.init(temp_dir, bare=True)

        return temp_dir, repo

    @staticmethod
    def clone_and_setup(source_repo_path: str) -> Tuple[str, Repo]:
        """
        Clone a repository and set it up for testing

        Args:
            source_repo_path: Path to source repository

        Returns:
            Tuple of (cloned_repo_path, Repo object)
        """
        clone_dir = tempfile.mkdtemp(prefix="test_clone_")
        repo = Repo.clone_from(source_repo_path, clone_dir)

        # Configure git
        repo.config_writer().set_value("user", "name", "Test User").release()
        repo.config_writer().set_value("user", "email", "test@example.com").release()

        return clone_dir, repo

    @staticmethod
    def cleanup(*paths: str) -> None:
        """
        Clean up temporary directories

        Args:
            *paths: Paths to directories to delete
        """
        for path in paths:
            if path and os.path.exists(path):
                shutil.rmtree(path, ignore_errors=True)
