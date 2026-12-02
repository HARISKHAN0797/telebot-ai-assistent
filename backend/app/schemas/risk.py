"""
Schemas for risk assessment
"""

from typing import Optional, List
from pydantic import BaseModel, Field


class RiskRequest(BaseModel):
    repository_url: str = Field(..., description="GitHub repository URL")
    change_request: str = Field(..., description="Description of the requested change")
    affected_files: Optional[List[str]] = Field(default_factory=list, description="List of affected files")


class RiskResponse(BaseModel):
    success: bool
    risk_level: str = Field(..., description="Risk level: Low, Medium, or High")
    risk_score: int = Field(..., description="Risk score from 0 to 100")
    affected_files_count: int = Field(..., description="Number of affected files")
    recommendation: str = Field(..., description="Recommendation based on risk level")
    reasons: List[str] = Field(default_factory=list, description="Reasons for the risk assessment")
