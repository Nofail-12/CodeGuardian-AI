
import pytest
from pydantic import ValidationError

from app.schemas.test_execution_report import (
    TestCaseReport,
    TestExecutionReport,
)


def test_valid_test_case_report():
    report = TestCaseReport(
        node_id="tests/test_sample.py::test_addition",
        outcome="passed",
        duration_seconds=0.05,
    )

    assert report.outcome == "passed"
    assert report.failure_details is None


def test_valid_failed_test_case_report():
    report = TestCaseReport(
        node_id="tests/test_sample.py::test_failure",
        outcome="failed",
        duration_seconds=0.1,
        failure_details="AssertionError: expected 5",
    )

    assert report.outcome == "failed"
    assert "AssertionError" in report.failure_details


def test_test_case_rejects_invalid_outcome():
    with pytest.raises(ValidationError):
        TestCaseReport(
            node_id="tests/test_sample.py::test_example",
            outcome="unknown",
        )


def test_test_case_rejects_negative_duration():
    with pytest.raises(ValidationError):
        TestCaseReport(
            node_id="tests/test_sample.py::test_example",
            outcome="passed",
            duration_seconds=-1,
        )


def test_test_case_rejects_empty_node_id():
    with pytest.raises(ValidationError):
        TestCaseReport(
            node_id="",
            outcome="passed",
        )


def test_valid_execution_report():
    report = TestExecutionReport(
        total_tests=3,
        passed=2,
        failed=1,
        duration_seconds=0.25,
        tests=[
            TestCaseReport(
                node_id="tests/test_sample.py::test_addition",
                outcome="passed",
                duration_seconds=0.05,
            ),
            TestCaseReport(
                node_id="tests/test_sample.py::test_failure",
                outcome="failed",
                duration_seconds=0.1,
                failure_details="AssertionError",
            ),
        ],
    )

    assert report.total_tests == 3
    assert report.passed == 2
    assert report.failed == 1
    assert len(report.tests) == 2


def test_execution_report_defaults():
    report = TestExecutionReport()

    assert report.total_tests == 0
    assert report.passed == 0
    assert report.failed == 0
    assert report.skipped == 0
    assert report.errors == 0
    assert report.tests == []
    assert report.timed_out is False
    assert report.output_truncated is False
    assert report.collection_errors == []


def test_execution_report_rejects_negative_counts():
    with pytest.raises(ValidationError):
        TestExecutionReport(passed=-1)


def test_execution_report_rejects_negative_duration():
    with pytest.raises(ValidationError):
        TestExecutionReport(duration_seconds=-1)


def test_test_case_rejects_unexpected_fields():
    with pytest.raises(ValidationError):
        TestCaseReport(
            node_id="tests/test_sample.py::test_example",
            outcome="passed",
            unexpected_field="value",
        )


def test_execution_report_rejects_unexpected_fields():
    with pytest.raises(ValidationError):
        TestExecutionReport(unexpected_field="value")
