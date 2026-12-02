"""
Schemas for commit and rollback operations
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field, field_validator


class CommitRequest(BaseModel):
    repository_url: str = Field(..., description="GitHub repository URL")
    change_request: str = Field(..., description="Description of the change")
    target_files: List[str] = Field(..., description="List of target files")
    risk_level: str = Field(..., description="Risk level of the change")
    preview: str = Field(..., description="Preview of the code modification (JSON with file changes)")
    validation_status: str = Field(..., description="Validation status (READY/NEEDS_REVIEW/FAILED)")
    push_to_github: bool = Field(default=False, description="Whether to push to GitHub immediately")
    modification_id: Optional[str] = Field(
        default=None,
        description="Approved modification record id (required by the server-side approval gate)")
    branch: Optional[str] = Field(default=None, description="Target branch (must match approved record)")

    @field_validator('repository_url')
    @classmethod
    def validate_github_url(cls, v):
        """Validate that the URL is a real github.com repository URL"""
        from app.services.github import GitHubService
        GitHubService.extract_owner_repo_from_url(v)
        return v


class CommitResponse(BaseModel):
    success: bool
    commit_id: str = Field(..., description="Unique commit identifier")
    git_sha: str = Field(..., description="Real Git commit SHA")
    timestamp: str = Field(..., description="Commit timestamp")
    status: str = Field(..., description="Commit status (COMMITTED/PUSHED/ROLLED_BACK)")
    branch: Optional[str] = Field(None, description="Branch name")
    message: str = Field(..., description="Commit message")
    pushed: bool = Field(..., description="Whether commit was pushed to GitHub")
    duplicate: bool = Field(default=False, description="Whether this was a duplicate of an existing commit")


class RollbackRequest(BaseModel):
    commit_id: str = Field(..., description="Commit ID to rollback to")
    push_to_github: bool = Field(default=False, description="Whether to push rollback to GitHub immediately")


class RollbackResponse(BaseModel):
    success: bool
    rollback_commit_id: str = Field(..., description="Rollback commit ID")
    git_sha: str = Field(..., description="Real Git revert commit SHA")
    original_commit_id: str = Field(..., description="Original commit ID being rolled back")
    original_git_sha: str = Field(..., description="Original Git commit SHA")
    timestamp: str = Field(..., description="Rollback timestamp")
    status: str = Field(..., description="Rollback status (ROLLED_BACK/PUSHED)")
    branch: Optional[str] = Field(None, description="Branch name")
    message: str = Field(..., description="Rollback message")
    pushed: bool = Field(..., description="Whether rollback was pushed to GitHub")


class CommitHistoryItem(BaseModel):
    commit_id: str
    git_sha: str
    timestamp: str
    repository_url: str
    change_request: str
    target_files: List[str]
    risk_level: str
    validation_status: str
    status: str
    branch: Optional[str] = None
    pushed_at: Optional[str] = None


class CommitHistoryResponse(BaseModel):
    success: bool
    commits: List[CommitHistoryItem] = Field(default_factory=list, description="List of commit history items")
    total_count: int = Field(..., description="Total number of commits")
