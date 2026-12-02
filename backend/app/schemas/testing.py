"""
Schemas for automated testing and validation
"""

from typing import Optional, List
from pydantic import BaseModel, Field


class ValidationRequest(BaseModel):
    target_files: List[str] = Field(..., description="List of target files to validate")
    risk_level: str = Field(..., description="Risk level of the change (Low, Medium, High)")
    preview: str = Field(..., description="Preview of the code modification")


class ValidationResponse(BaseModel):
    success: bool
    syntax_check: str = Field(..., description="Syntax check result (PASS/FAIL)")
    validation_check: str = Field(..., description="Validation check result (PASS/FAIL)")
    overall_status: str = Field(..., description="Overall status (READY/NEEDS_REVIEW/FAILED)")
    recommendation: str = Field(..., description="Recommendation based on validation results")
    issues: List[str] = Field(default_factory=list, description="List of identified issues")
    static_validation: Optional[dict] = Field(default=None, description="Tier-1 static/AST validation results")
    runtime_validation: Optional[dict] = Field(default=None, description="Tier-2 sandboxed runtime execution results")
