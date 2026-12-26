
from uuid import uuid4

from app.schemas.test_execution_report import (
    TestCaseReport,
    TestCollectionError,
    TestExecutionReport,
)
from app.services.github_test_report_formatter import (
    GitHubTestReportFormatter,
)


def test_format_report_includes_summary_and_marker():
    test_run_id = uuid4()

    report = TestExecutionReport(
        total_tests=10,
        passed=8,
        failed=1,
        skipped=1,
        duration_seconds=4.25,
        tests=[
            TestCaseReport(
                node_id="tests/test_example.py::test_failure",
                outcome="failed",
                failure_details="AssertionError: expected 1, got 2",
            )
        ],
    )

    result = GitHubTestReportFormatter.format_report(
        test_run_id,
        "failed",
        report,
    )

    assert f"{test_run_id}" in result
    assert "CodeGuardian AI — Test Execution Report" in result
    assert "FAILED" in result
    assert "| Total tests | 10 |" in result
    assert "| Passed | 8 |" in result
    assert "| Failed | 1 |" in result
    assert "| Skipped | 1 |" in result
    assert "| Pass rate | 80.00% |" in result
    assert "| Duration | 4.25s |" in result


def test_format_report_includes_failure_details():
    report = TestExecutionReport(
        total_tests=1,
        failed=1,
        tests=[
            TestCaseReport(
                node_id="tests/test_auth.py::test_login",
                outcome="failed",
                failure_details="AssertionError: login failed",
            )
        ],
    )

    result = GitHubTestReportFormatter.format_report(
        uuid4(),
        "failed",
        report,
    )

    assert "### Failed tests" in result
    assert "tests/test_auth.py::test_login" in result
    assert "AssertionError: login failed" in result


def test_format_report_limits_failure_details():
    details = "X" * 3000

    report = TestExecutionReport(
        total_tests=1,
        failed=1,
        tests=[
            TestCaseReport(
                node_id="tests/test_example.py::test_failure",
                outcome="failed",
                failure_details=details,
            )
        ],
    )

    result = GitHubTestReportFormatter.format_report(
        uuid4(),
        "failed",
        report,
    )

    assert details[:1500] in result
    assert result.count("X") == 1500


def test_format_report_limits_number_of_failures():
    report = TestExecutionReport(
        total_tests=12,
        failed=12,
        tests=[
            TestCaseReport(
                node_id=f"tests/test_example.py::test_{index}",
                outcome="failed",
                failure_details="Failure",
            )
            for index in range(12)
        ],
    )

    result = GitHubTestReportFormatter.format_report(
        uuid4(),
        "failed",
        report,
    )

    assert "test_9" in result
    assert "test_10" not in result
    assert "...and 2 more failing tests." in result


def test_format_report_includes_execution_warnings():
    report = TestExecutionReport(
        timed_out=True,
        output_truncated=True,
    )

    result = GitHubTestReportFormatter.format_report(
        uuid4(),
        "error",
        report,
    )

    assert "Execution timed out." in result
    assert "Execution output was truncated." in result


def test_format_report_includes_collection_errors():
    report = TestExecutionReport(
        collection_errors=[
            TestCollectionError(
                node_id="tests/test_invalid.py",
                details="ImportError: module not found",
            )
        ]
    )

    result = GitHubTestReportFormatter.format_report(
        uuid4(),
        "error",
        report,
    )

    assert "### Collection errors" in result
    assert "tests/test_invalid.py" in result
    assert "ImportError: module not found" in result


def test_format_report_handles_zero_tests():
    report = TestExecutionReport()

    result = GitHubTestReportFormatter.format_report(
        uuid4(),
        "passed",
        report,
    )

    assert "| Total tests | 0 |" in result
    assert "| Pass rate | 0.00% |" in result
