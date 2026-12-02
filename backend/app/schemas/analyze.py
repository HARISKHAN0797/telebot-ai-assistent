"""
Schemas for repository analysis
"""

from typing import Optional
from pydantic import BaseModel, Field, field_validator


class RepositoryURLRequest(BaseModel):
    repo_url: str = Field(..., description="GitHub repository URL")

    @field_validator('repo_url')
    @classmethod
    def validate_github_url(cls, v):
        """Validate that the URL is a GitHub repository URL"""
        if not v:
            raise ValueError("Repository URL cannot be empty")
        
        v = v.strip()
        
        # Check if it's a valid GitHub URL
        if not v.startswith('https://github.com/') and not v.startswith('http://github.com/'):
            raise ValueError("URL must be a GitHub repository URL")
        
        # Basic GitHub URL format check
        parts = v.replace('https://github.com/', '').replace('http://github.com/', '').split('/')
        if len(parts) < 2:
            raise ValueError("Invalid GitHub repository URL format")
        
        return v


class AnalysisResponse(BaseModel):
    success: bool
    message: str
    repo_url: str


class RepositoryAnalysisResponse(BaseModel):
    success: bool
    repository_name: str | None = None
    repository_url: str | None = None
    languages: list[str] = []
    frameworks: list[str] = []
    dependencies_count: int = 0
    file_count: int = 0
    risk_score: int = 0
    summary: str | None = None


class TreeNode(BaseModel):
    name: str
    type: str = Field(..., description="Either 'file' or 'directory'")
    children: list['TreeNode'] = Field(default_factory=list)


class RepositoryTreeResponse(BaseModel):
    success: bool
    repository_name: str | None = None
    tree: list[TreeNode] = Field(default_factory=list)
