from datetime import datetime, timezone
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.schemas.test_analytics import (
    TestAnalyticsResponse,
    TestDurationTrend,
    TestFailureTrend,
    TestRunComparison,
    TestStatistics,
)


def test_test_statistics_accepts_valid_data():
    statistics = TestStatistics(
        total_executions=5,
        executions_with_reports=4,
        executions_without_reports=1,
        total_tests=20,
        passed=15,
        failed=3,
        skipped=1,
        errors=1,
        pass_rate_percent=75.0,
        failure_rate_percent=15.0,
    )

    assert statistics.total_tests == 20
    assert statistics.pass_rate_percent == 75.0


@pytest.mark.parametrize(
    "field,value",
    [
        ("total_tests", -1),
        ("passed", -1),
        ("failed", -1),
        ("pass_rate_percent", -1),
        ("pass_rate_percent", 101),
        ("failure_rate_percent", 101),
    ],
)
def test_test_statistics_rejects_invalid_values(field, value):
    data = {
        "total_executions": 1,
        "executions_with_reports": 1,
        "executions_without_reports": 0,
        "total_tests": 1,
        "passed": 1,
        "failed": 0,
        "skipped": 0,
        "errors": 0,
        "pass_rate_percent": 100.0,
        "failure_rate_percent": 0.0,
    }
    data[field] = value

    with pytest.raises(ValidationError):
        TestStatistics(**data)


def test_test_run_comparison_accepts_valid_data():
    comparison = TestRunComparison(
        latest_run_id=uuid4(),
        previous_run_id=uuid4(),
        latest_status="passed",
        previous_status="failed",
        latest_pass_rate_percent=90.0,
        previous_pass_rate_percent=70.0,
        pass_rate_change_percentage_points=20.0,
        latest_duration_seconds=2.5,
        previous_duration_seconds=3.0,
        duration_change_seconds=-0.5,
    )

    assert comparison.pass_rate_change_percentage_points == 20.0
    assert comparison.duration_change_seconds == -0.5


def test_test_run_comparison_allows_missing_previous_run():
    comparison = TestRunComparison(
        latest_run_id=uuid4(),
        latest_status="passed",
        latest_pass_rate_percent=100.0,
        latest_duration_seconds=1.0,
    )

    assert comparison.previous_run_id is None
    assert comparison.previous_pass_rate_percent is None


def test_test_failure_trend_accepts_valid_data():
    trend = TestFailureTrend(
        node_id="tests/test_example.py::test_example",
        failure_count=4,
        affected_runs=3,
        latest_failure_at=datetime.now(timezone.utc),
        latest_failure_details="AssertionError",
    )

    assert trend.failure_count == 4
    assert trend.affected_runs == 3


def test_test_failure_trend_rejects_zero_failures():
    with pytest.raises(ValidationError):
        TestFailureTrend(
            node_id="tests/test_example.py::test_example",
            failure_count=0,
            affected_runs=1,
            latest_failure_at=datetime.now(timezone.utc),
        )


def test_test_duration_trend_accepts_valid_data():
    trend = TestDurationTrend(
        test_run_id=uuid4(),
        created_at=datetime.now(timezone.utc),
        status="passed",
        duration_seconds=2.5,
        total_tests=10,
        passed=10,
        failed=0,
        skipped=0,
        errors=0,
    )

    assert trend.duration_seconds == 2.5
    assert trend.total_tests == 10


def test_test_analytics_response_accepts_valid_data():
    response = TestAnalyticsResponse(
        code_review_id=uuid4(),
        statistics=TestStatistics(
            total_executions=1,
            executions_with_reports=1,
            executions_without_reports=0,
            total_tests=2,
            passed=2,
            failed=0,
            skipped=0,
            errors=0,
            pass_rate_percent=100.0,
            failure_rate_percent=0.0,
        ),
    )

    assert response.comparison is None
    assert response.failure_trends == []
    assert response.duration_trends == []


def test_test_analytics_response_rejects_extra_fields():
    with pytest.raises(ValidationError):
        TestAnalyticsResponse(
            code_review_id=uuid4(),
            statistics={},
            unexpected_field="not allowed",
        )
