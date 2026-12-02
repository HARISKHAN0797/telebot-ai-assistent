"""
Automated Testing and Validation Service for TeleBot
Validates code changes before actual implementation
"""

import logging
import ast
from typing import List, Dict

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class TestingService:
    """Service for automated testing and validation"""

    # File patterns that are prone to syntax errors
    SYNTAX_RISK_PATTERNS = [
        "async",
        "await",
        "decorator",
        "lambda",
        "comprehension",
        "regex",
        "exception",
        "try",
        "except",
        "finally",
    ]

    # File patterns that require additional validation
    VALIDATION_RISK_PATTERNS = [
        "database",
        "sql",
        "query",
        "migration",
        "schema",
        "model",
        "api",
        "endpoint",
        "auth",
        "security",
        "crypto",
        "file",
        "network",
        "thread",
        "process",
    ]

    @staticmethod
    def run_syntax_check(preview: str) -> Dict:
        """
        Run syntax check on Python code in preview

        Args:
            preview: Python source code to validate

        Returns:
            Dictionary with syntax check results
        """
        logger.info("Running syntax check on preview code")

        issues = []
        passed = True

        # Check if preview is empty or only whitespace
        if not preview or not preview.strip():
            issues.append("Preview is empty or contains only whitespace - no code to validate")
            passed = False
            result = {
                "status": "FAIL",
                "issues": issues
            }
            logger.info(f"Syntax check completed: {result['status']} - empty preview")
            return result

        # Use ast.parse() to validate Python syntax
        try:
            ast.parse(preview)
            logger.info("Python syntax validation passed")
        except SyntaxError as e:
            # Extract meaningful syntax error information
            error_msg = f"Syntax error at line {e.lineno}: {e.msg}"
            if e.text:
                error_msg += f" - '{e.text.strip()}'"
            issues.append(error_msg)
            passed = False
            logger.warning(f"Syntax validation failed: {error_msg}")

        result = {
            "status": "PASS" if passed else "FAIL",
            "issues": issues
        }

        logger.info(f"Syntax check completed: {result['status']}")
        return result

    @staticmethod
    def run_validation(target_files: List[str], risk_level: str, preview: str) -> Dict:
        """
        Run validation on target files and preview

        Args:
            target_files: List of file paths to validate
            risk_level: Risk level of the change
            preview: Preview of the code modification

        Returns:
            Dictionary with validation results
        """
        logger.info(f"Running validation on {len(target_files)} files")
        logger.info(f"Risk level: {risk_level}")
        logger.info(f"Preview: {preview}")

        issues = []
        passed = True

        # Check for high-risk files
        for file_path in target_files:
            file_lower = file_path.lower()

            # Check for validation risk patterns
            if any(pattern in file_lower for pattern in TestingService.VALIDATION_RISK_PATTERNS):
                issues.append(f"{file_path}: Requires additional validation and testing")

        # High-risk changes always require extra validation
        if risk_level.lower() == "high":
            issues.append("High-risk change requires comprehensive testing")
            # Don't fail immediately, just note it for overall status

        # Check preview for common issues (if preview is not empty)
        if preview and preview.strip():
            preview_lower = preview.lower()
            if "regex" in preview_lower and "error handling" not in preview_lower:
                issues.append("Regex validation should include error handling")
                passed = False

            if "database" in preview_lower and "migration" not in preview_lower:
                issues.append("Database changes should include migration scripts")
                passed = False

            if "api" in preview_lower and "documentation" not in preview_lower:
                issues.append("API changes should include API documentation")
                passed = False

        result = {
            "status": "PASS" if passed else "FAIL",
            "issues": issues
        }

        logger.info(f"Validation completed: {result['status']}")
        return result

    @staticmethod
    def generate_test_report(syntax_result: Dict, validation_result: Dict, risk_level: str) -> Dict:
        """
        Generate comprehensive test report

        Args:
            syntax_result: Result from syntax check
            validation_result: Result from validation check
            risk_level: Risk level of the change

        Returns:
            Complete test report
        """
        logger.info("Generating test report")

        issues = []
        issues.extend(syntax_result.get("issues", []))
        issues.extend(validation_result.get("issues", []))

        # Determine overall status
        if syntax_result["status"] == "PASS" and validation_result["status"] == "PASS":
            if risk_level.lower() == "high":
                overall_status = "NEEDS_REVIEW"
                recommendation = "Proceed with caution - high risk change requires thorough testing"
            else:
                overall_status = "READY"
                recommendation = "Safe to proceed with standard testing"
        else:
            overall_status = "FAILED"
            recommendation = "Fix identified issues before proceeding"

        logger.info(f"Test report generated: {overall_status}")
        logger.info(f"Recommendation: {recommendation}")

        return {
            "overall_status": overall_status,
            "recommendation": recommendation,
            "issues": issues
        }

    @staticmethod
    def get_overall_status(syntax_check: str, validation_check: str, risk_level: str) -> str:
        """
        Determine overall status based on individual checks

        Args:
            syntax_check: Syntax check result (PASS/FAIL)
            validation_check: Validation check result (PASS/FAIL)
            risk_level: Risk level of the change

        Returns:
            Overall status (READY/NEEDS_REVIEW/FAILED)
        """
        if syntax_check == "FAIL" or validation_check == "FAIL":
            return "FAILED"
        elif risk_level.lower() == "high":
            return "NEEDS_REVIEW"
        else:
            return "READY"

    @staticmethod
    def validate_change(target_files: List[str], risk_level: str, preview: str) -> Dict:
        """
        Complete validation of a code change

        Args:
            target_files: List of target files to validate
            risk_level: Risk level of the change
            preview: Preview of the code modification

        Returns:
            Complete validation report
        """
        logger.info("Starting validation process")
        logger.info(f"Target files: {target_files}")
        logger.info(f"Risk level: {risk_level}")

        try:
            # Run syntax check on preview code
            syntax_result = TestingService.run_syntax_check(preview)

            # Run validation check
            validation_result = TestingService.run_validation(target_files, risk_level, preview)

            # Generate test report
            test_report = TestingService.generate_test_report(
                syntax_result,
                validation_result,
                risk_level
            )

            # Get overall status
            overall_status = TestingService.get_overall_status(
                syntax_result["status"],
                validation_result["status"],
                risk_level
            )

            result = {
                "syntax_check": syntax_result["status"],
                "validation_check": validation_result["status"],
                "overall_status": overall_status,
                "recommendation": test_report["recommendation"],
                "issues": test_report["issues"]
            }

            logger.info(f"Validation completed: {overall_status}")
            return result

        except Exception as e:
            logger.error(f"Error during validation: {str(e)}")
            raise ValueError(f"Failed to validate change: {str(e)}")
