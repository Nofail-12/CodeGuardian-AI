import json
import math
from typing import Any

from pydantic import ValidationError

from app.schemas.test_execution_report import (
    TestCaseReport,
    TestCollectionError,
    TestExecutionReport,
)

class PytestReportParsingError(Exception):
    """Raised when a pytest JSON report cannot be parsed."""


class PytestReportParser:
    """Parse untrusted pytest JSON reports into structured results."""

    MAX_REPORT_SIZE = 1_000_000
    MAX_TESTS = 1000
    MAX_COLLECTION_ERRORS = 100
    MAX_NODE_ID_LENGTH = 2000
    MAX_FAILURE_DETAILS_LENGTH = 50000
    MAX_COLLECTORS = 500

    @classmethod
    def parse(cls, report_content: bytes) -> TestExecutionReport:
        """Parse and validate a pytest JSON report."""

        if not isinstance(report_content, bytes):
            raise PytestReportParsingError(
                "Report content must be bytes."
            )

        if not report_content:
            raise PytestReportParsingError(
                "Report content is empty."
            )

        if len(report_content) > cls.MAX_REPORT_SIZE:
            raise PytestReportParsingError(
                "Report exceeds the maximum allowed size."
            )

        try:
            report = json.loads(report_content)
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PytestReportParsingError(
                "Report contains invalid JSON."
            ) from exc

        if not isinstance(report, dict):
            raise PytestReportParsingError(
                "Report root must be a JSON object."
            )

        try:
            return cls._build_report(report)
        except (ValidationError, TypeError, ValueError) as exc:
            raise PytestReportParsingError(
                "Report contains invalid data."
            ) from exc

    @staticmethod
    def _is_valid_duration(value: Any) -> bool:
        if isinstance(value, bool) or not isinstance(
            value, (int, float)
        ):
            return False

        try:
            return math.isfinite(value) and value >= 0
        except OverflowError:
            return False

    @classmethod
    def _build_report(cls, raw: dict[str, Any]) -> TestExecutionReport:
        summary = raw.get("summary")
        tests = raw.get("tests", [])
        collectors = raw.get("collectors", [])

        if not isinstance(summary, dict):
            raise PytestReportParsingError(
                "Report summary is missing or invalid."
            )

        if not isinstance(tests, list):
            raise PytestReportParsingError(
                "Report tests field must be a list."
            )

        if not isinstance(collectors, list):
            raise PytestReportParsingError(
                "Report collectors field must be a list."
            )

        if len(tests) > cls.MAX_TESTS:
            raise PytestReportParsingError(
                "Report contains too many test results."
            )

        if len(collectors) > cls.MAX_COLLECTORS:
            raise PytestReportParsingError(
                "Report contains too many collectors."
            )

        test_reports = [
            cls._parse_test(test)
            for test in tests
        ]

        collection_errors = [
            cls._parse_collection_error(collector)
            for collector in collectors
            if isinstance(collector, dict)
            and collector.get("outcome") == "failed"
        ]

        if len(collection_errors) > cls.MAX_COLLECTION_ERRORS:
            raise PytestReportParsingError(
                "Report contains too many collection errors."
            )

        passed = cls._count(summary, "passed")
        failed = cls._count(summary, "failed")
        skipped = cls._count(summary, "skipped")
        total = cls._count(summary, "total")

        test_outcomes = {
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
        }

        if total != passed + failed + skipped:
            raise PytestReportParsingError(
                "Test summary counts do not match total tests."
            )

        if total != len(test_reports):
            raise PytestReportParsingError(
                "Test summary total does not match individual test results."
            )

        for outcome, expected_count in test_outcomes.items():
            actual_count = sum(
                test.outcome == outcome
                for test in test_reports
            )

            if actual_count != expected_count:
                raise PytestReportParsingError(
                    f"Test summary count for '{outcome}' is inconsistent."
                )

        duration = raw.get("duration", 0.0)

        if not cls._is_valid_duration(duration):
            raise PytestReportParsingError(
                "Report duration is invalid."
            )

        errors = len(collection_errors) + sum(
            test.outcome == "error"
            for test in test_reports
        )

        return TestExecutionReport(
            total_tests=total,
            passed=passed,
            failed=failed,
            skipped=skipped,
            errors=errors,
            duration_seconds=duration,
            tests=test_reports,
            collection_errors=collection_errors,
        )

    @staticmethod
    def _count(summary: dict[str, Any], key: str) -> int:
        value = summary.get(key, 0)

        if isinstance(value, bool) or not isinstance(value, int):
            raise PytestReportParsingError(
                f"Report summary field '{key}' is invalid."
            )

        if value < 0:
            raise PytestReportParsingError(
                f"Report summary field '{key}' cannot be negative."
            )

        return value

    @classmethod
    def _parse_test(cls, raw: Any) -> TestCaseReport:
        if not isinstance(raw, dict):
            raise PytestReportParsingError(
                "Test result must be an object."
            )

        node_id = raw.get("nodeid")
        outcome = raw.get("outcome")

        if not isinstance(node_id, str) or not node_id:
            raise PytestReportParsingError(
                "Test result has an invalid node ID."
            )

        if len(node_id) > cls.MAX_NODE_ID_LENGTH:
            raise PytestReportParsingError(
                "Test node ID exceeds the maximum length."
            )

        if outcome not in {"passed", "failed", "skipped", "error"}:
            raise PytestReportParsingError(
                "Test result has an unsupported outcome."
            )

        duration = 0.0
        failure_details = None

        for phase in ("setup", "call", "teardown"):
            phase_data = raw.get(phase)

            if not isinstance(phase_data, dict):
                continue

            phase_duration = phase_data.get("duration", 0.0)

            if not cls._is_valid_duration(phase_duration):
                raise PytestReportParsingError(
                    "Test phase duration is invalid."
                )

            duration += phase_duration

            if not math.isfinite(duration):
                raise PytestReportParsingError(
                    "Total test duration is invalid."
                )

            if failure_details is None:
                failure_details = phase_data.get("longrepr")

        if failure_details is not None:
            if not isinstance(failure_details, str):
                raise PytestReportParsingError(
                    "Test failure details must be a string."
                )

            failure_details = failure_details[
                :cls.MAX_FAILURE_DETAILS_LENGTH
            ]

        return TestCaseReport(
            node_id=node_id,
            outcome=outcome,
            duration_seconds=duration,
            failure_details=failure_details,
        )

    @classmethod
    def _parse_collection_error(
        cls,
        raw: dict[str, Any],
    ) -> TestCollectionError:
        node_id = raw.get("nodeid")
        details = raw.get("longrepr")

        if not isinstance(node_id, str) or not node_id:
            raise PytestReportParsingError(
                "Collection error has an invalid node ID."
            )

        if not isinstance(details, str) or not details:
            raise PytestReportParsingError(
                "Collection error details are missing."
            )

        return TestCollectionError(
            node_id=node_id[:cls.MAX_NODE_ID_LENGTH],
            details=details[:cls.MAX_FAILURE_DETAILS_LENGTH],
        )
