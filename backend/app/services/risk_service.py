"""
Risk Assessment Service for TeleBot
Evaluates the impact of code changes before AI modification
"""

import logging
from typing import List, Dict

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class RiskService:
    """Service for assessing code change risks"""

    # High-risk file patterns
    HIGH_RISK_PATTERNS = [
        "auth",
        "authentication",
        "login",
        "password",
        "credential",
        "security",
        "database",
        "db",
        "migration",
        "config",
        "configuration",
        "setting",
        "settings",
        "env",
        "environment",
        "secret",
        "token",
        "key",
        "crypto",
        "encryption",
        "permission",
        "role",
        "acl",
        "firewall",
        "middleware",
        "proxy",
        "gateway",
    ]

    # Medium-risk file patterns
    MEDIUM_RISK_PATTERNS = [
        "api",
        "controller",
        "service",
        "handler",
        "route",
        "router",
        "endpoint",
        "model",
        "schema",
        "dto",
        "repository",
        "dao",
        "business",
        "logic",
        "core",
        "util",
        "helper",
    ]

    # Low-risk file patterns
    LOW_RISK_PATTERNS = [
        "readme",
        "doc",
        "documentation",
        "comment",
        "test",
        "spec",
        "mock",
        "fixture",
        "style",
        "css",
        "scss",
        "less",
        "asset",
        "image",
        "icon",
        "font",
        "locale",
        "i18n",
        "translation",
        "text",
        "label",
        "message",
    ]

    @staticmethod
    def calculate_risk(affected_files: List[str], change_request: str) -> Dict:
        """
        Calculate risk score based on affected files and change request

        Args:
            affected_files: List of file paths that will be affected
            change_request: Description of the requested change

        Returns:
            Dictionary with risk assessment details
        """
        logger.info(f"Calculating risk for {len(affected_files)} affected files")
        logger.info(f"Change request: {change_request}")

        file_count = len(affected_files)
        risk_score = 0
        reasons = []

        # Base score from file count (aligned with requirements)
        if file_count <= 2:
            risk_score += 5
            reasons.append("Limited number of files affected")
        elif file_count <= 5:
            risk_score += 20
            reasons.append("Moderate number of files affected")
        else:
            risk_score += 35
            reasons.append("Large number of files affected")

        # Analyze each file for risk patterns
        high_risk_files = []
        medium_risk_files = []
        low_risk_files = []

        for file_path in affected_files:
            file_lower = file_path.lower()

            # Check for high-risk patterns
            if any(pattern in file_lower for pattern in RiskService.HIGH_RISK_PATTERNS):
                risk_score += 30
                high_risk_files.append(file_path)
                reasons.append(f"High-risk file impacted: {file_path}")

            # Check for medium-risk patterns
            elif any(pattern in file_lower for pattern in RiskService.MEDIUM_RISK_PATTERNS):
                risk_score += 10
                medium_risk_files.append(file_path)
                reasons.append(f"Medium-risk file impacted: {file_path}")

            # Check for low-risk patterns
            elif any(pattern in file_lower for pattern in RiskService.LOW_RISK_PATTERNS):
                risk_score += 0
                low_risk_files.append(file_path)

            # Default to medium risk for unknown files
            else:
                risk_score += 5

        # Analyze change request for risk indicators
        change_lower = change_request.lower()

        # High-risk change keywords
        high_risk_keywords = [
            "authentication",
            "authorization",
            "security",
            "database",
            "migration",
            "schema",
            "delete",
            "remove",
            "critical",
            "production",
            "deploy",
        ]

        # Medium-risk change keywords
        medium_risk_keywords = [
            "api",
            "endpoint",
            "business logic",
            "service",
            "update",
            "modify",
            "refactor",
            "change",
        ]

        if any(keyword in change_lower for keyword in high_risk_keywords):
            risk_score += 15
            reasons.append("Change involves high-risk operation")

        elif any(keyword in change_lower for keyword in medium_risk_keywords):
            risk_score += 5
            reasons.append("Change involves medium-risk operation")

        # Cap risk score at 100
        risk_score = min(100, risk_score)

        logger.info(f"Risk score calculated: {risk_score}")
        logger.info(f"High-risk files: {len(high_risk_files)}")
        logger.info(f"Medium-risk files: {len(medium_risk_files)}")
        logger.info(f"Low-risk files: {len(low_risk_files)}")

        return {
            "risk_score": risk_score,
            "affected_files_count": file_count,
            "high_risk_files": high_risk_files,
            "medium_risk_files": medium_risk_files,
            "low_risk_files": low_risk_files,
            "reasons": reasons,
        }

    @staticmethod
    def get_risk_level(risk_score: int) -> str:
        """
        Determine risk level based on risk score

        Args:
            risk_score: Risk score from 0 to 100

        Returns:
            Risk level: "Low", "Medium", or "High"
        """
        if risk_score < 40:
            return "Low"
        elif risk_score < 70:
            return "Medium"
        else:
            return "High"

    @staticmethod
    def generate_risk_report(risk_data: Dict) -> Dict:
        """
        Generate comprehensive risk report

        Args:
            risk_data: Risk assessment data from calculate_risk

        Returns:
            Complete risk report with recommendations
        """
        risk_score = risk_data["risk_score"]
        risk_level = RiskService.get_risk_level(risk_score)
        affected_files_count = risk_data["affected_files_count"]
        reasons = risk_data["reasons"]

        # Generate recommendation based on risk level
        if risk_level == "Low":
            recommendation = "Proceed with standard testing"
        elif risk_level == "Medium":
            recommendation = "Proceed with comprehensive testing and code review"
        else:
            recommendation = "Requires thorough testing, security review, and stakeholder approval"

        logger.info(f"Risk report generated: {risk_level} risk, score: {risk_score}")

        return {
            "risk_level": risk_level,
            "risk_score": risk_score,
            "affected_files_count": affected_files_count,
            "recommendation": recommendation,
            "reasons": reasons[:5],  # Limit to top 5 reasons
        }

    @staticmethod
    def assess_change_risk(repository_url: str, change_request: str, affected_files: List[str] = None) -> Dict:
        """
        Complete risk assessment for a code change

        Args:
            repository_url: GitHub repository URL
            change_request: Description of the requested change
            affected_files: Optional list of affected files (can be empty/None for analysis-only)

        Returns:
            Complete risk assessment report
        """
        logger.info(f"Starting risk assessment for: {repository_url}")
        logger.info(f"Change request: {change_request}")

        # If no affected files provided, analyze the change request only
        if not affected_files:
            affected_files = []
            logger.warning("No affected files provided, analyzing change request only")

        # Calculate risk
        risk_data = RiskService.calculate_risk(affected_files, change_request)

        # Generate report
        report = RiskService.generate_risk_report(risk_data)

        logger.info(f"Risk assessment completed: {report['risk_level']} risk")

        return report
