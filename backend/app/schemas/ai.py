"""
Schemas for AI code modification
"""

from typing import Optional, List
from pydantic import BaseModel, Field


class AIRequest(BaseModel):
    repository_url: str = Field(..., description="GitHub repository URL")
    change_request: str = Field(..., description="Description of the requested change")


class AIResponse(BaseModel):
    success: bool
    target_files: List[str] = Field(default_factory=list, description="List of target files identified by AI")
    modification_summary: str = Field(..., description="Summary of the suggested modification")
    preview: str = Field(..., description="Preview of the code modification")
    status: str = Field(..., description="Status of the modification (e.g., 'Ready for Review')")
    provider: Optional[str] = Field(default=None, description="AI provider used (openrouter/local_fallback)")
    model: Optional[str] = Field(default=None, description="Model identifier used by the provider")
    fallback_used: Optional[bool] = Field(default=None, description="True if a fallback provider was used")
    blast_radius: Optional[dict] = Field(default=None, description="Deterministic blast-radius risk analysis")
