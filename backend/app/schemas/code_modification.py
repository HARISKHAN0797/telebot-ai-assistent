"""
Schemas for AI code modification
"""

from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field


class FileChange(BaseModel):
    file: str = Field(..., description="File path that was modified")
    line: int = Field(..., description="Line number of the change")
    old: str = Field(..., description="Original code line")
    new: str = Field(..., description="Modified code line")


class DiffPreview(BaseModel):
    file: str = Field(..., description="File path for the diff")
    changes: List[FileChange] = Field(default_factory=list, description="List of code changes")
    unified_diff: str = Field(default="", description="Unified-diff style string for frontend rendering")


class CodeModificationRequest(BaseModel):
    repository_url: str = Field(..., description="GitHub repository URL")
    change_request: str = Field(..., description="Description of the requested change")
    target_files: List[str] = Field(..., description="List of target files to modify")


class CodeModificationResponse(BaseModel):
    success: bool
    risk_level: str = Field(..., description="Risk level of the modification (Low/Medium/High)")
    files_modified: int = Field(..., description="Number of files modified")
    preview: DiffPreview = Field(..., description="Diff preview of the changes")
    modification_summary: str = Field(..., description="Summary of the modification")
    recommendations: List[str] = Field(default_factory=list, description="Recommendations for the change")
    all_changes: List[FileChange] = Field(default_factory=list, description="All file changes across all target files")
    syntax_issues: List[str] = Field(default_factory=list, description="Python syntax issues found in generated code")
    provider: Optional[str] = Field(default=None, description="AI provider used (openrouter)")
    model: Optional[str] = Field(default=None, description="Model identifier used by the provider")
    fallback_used: Optional[bool] = Field(default=None, description="True if OpenRouter fallback was used")
    attempt_count: Optional[int] = Field(default=None, description="Number of generation attempts incl. self-repair")
    repair_history: Optional[list] = Field(default=None, description="Per-attempt repair metadata")
    signature_changes: Optional[list] = Field(default=None, description="Exported signature changes detected")
    impact_analysis: Optional[dict] = Field(default=None, description="Change impact analysis results")
