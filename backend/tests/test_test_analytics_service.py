from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.schemas.test_execution_report import TestExecutionReport
from app.services.test_analytics_service import (
    TestAnalyticsAccessError,
    TestAnalyticsService,
    TestAnalyticsServiceError,
    TestAnalyticsValidationError,
)


def make_report(
    *,
    passed=0,
    failed=0,
    skipped=0,
    errors=0,
    duration=1.0,
    tests=None,
    collection_errors=None,
):
    return TestExecutionReport(
        total_tests=passed + failed + skipped + errors,
        passed=passed,
        failed=failed,
        skipped=skipped,
        errors=errors,
        duration_seconds=duration,
        tests=tests or [],
        collection_errors=collection_errors or [],
    ).model_dump(mode="json")


def make_run(
    *,
    status="passed",
    report=None,
    created_at=None,
):
    return SimpleNamespace(
        id=uuid4(),
        status=status,
        report=report,
        created_at=created_at or datetime.now(timezone.utc),
    )


@pytest.fixture
def service():
    db = MagicMock()
    analytics_repository = MagicMock()

    instance = TestAnalyticsService(
        db,
        analytics_repository=analytics_repository,
    )

    instance.connection_repository = MagicMock()
    instance.review_repository = MagicMock()

    connection = SimpleNamespace(id=uuid4())
    review = SimpleNamespace(id=uuid4())

    instance.connection_repository.get_by_user_id.return_value = (
        connection
    )
    instance.review_repository.get_by_id_and_connection_id.return_value = (
        review
    )

    return instance


def test_get_analytics_calculates_statistics(service):
    runs = [
        make_run(
            status="failed",
            report=make_report(
                passed=2,
                failed=1,
                skipped=1,
                duration=2.5,
            ),
        ),
        make_run(report=None),
    ]

    service.analytics_repository.get_recent_runs.return_value = runs

    result = service.get_analytics(uuid4(), uuid4())

    assert result.statistics.total_executions == 2
    assert result.statistics.executions_with_reports == 1
    assert result.statistics.executions_without_reports == 1
    assert result.statistics.total_tests == 4
    assert result.statistics.passed == 2
    assert result.statistics.failed == 1
    assert result.statistics.skipped == 1
    assert result.statistics.pass_rate_percent == 50.0
    assert result.statistics.failure_rate_percent == 25.0


def test_get_analytics_compares_latest_two_reported_runs(service):
    now = datetime.now(timezone.utc)

    latest = make_run(
        status="passed",
        report=make_report(
            passed=9,
            failed=1,
            duration=2.0,
        ),
        created_at=now,
    )

    previous = make_run(
        status="failed",
        report=make_report(
            passed=6,
            failed=4,
            duration=3.0,
        ),
        created_at=now - timedelta(minutes=1),
    )

    service.analytics_repository.get_recent_runs.return_value = [
        latest,
        make_run(report=None),
        previous,
    ]

    result = service.get_analytics(uuid4(), uuid4())
    comparison = result.comparison

    assert comparison.latest_run_id == latest.id
    assert comparison.previous_run_id == previous.id
    assert comparison.latest_pass_rate_percent == 90.0
    assert comparison.previous_pass_rate_percent == 60.0
    assert comparison.pass_rate_change_percentage_points == 30.0
    assert comparison.duration_change_seconds == -1.0


def test_get_analytics_returns_no_comparison_without_reports(service):
    service.analytics_repository.get_recent_runs.return_value = [
        make_run(report=None),
    ]

    result = service.get_analytics(uuid4(), uuid4())

    assert result.comparison is None
    assert result.duration_trends == []
    assert result.failure_trends == []
    assert result.statistics.total_executions == 1
    assert result.statistics.executions_without_reports == 1


def test_get_analytics_handles_zero_test_denominator(service):
    run = make_run(
        report=make_report(duration=0.1),
    )

    service.analytics_repository.get_recent_runs.return_value = [run]

    result = service.get_analytics(uuid4(), uuid4())

    assert result.statistics.total_tests == 0
    assert result.statistics.pass_rate_percent == 0.0
    assert result.statistics.failure_rate_percent == 0.0


def test_get_analytics_identifies_recurring_failures(service):
    now = datetime.now(timezone.utc)
    node_id = "tests/test_user.py::test_create_user"

    latest = make_run(
        status="failed",
        created_at=now,
        report=make_report(
            failed=1,
            tests=[
                {
                    "node_id": node_id,
                    "outcome": "failed",
                    "duration_seconds": 0.2,
                    "failure_details": "Latest assertion failure",
                },
            ],
        ),
    )

    previous = make_run(
        status="failed",
        created_at=now - timedelta(minutes=1),
        report=make_report(
            failed=1,
            tests=[
                {
                    "node_id": node_id,
                    "outcome": "error",
                    "duration_seconds": 0.1,
                    "failure_details": "Previous execution error",
                },
            ],
        ),
    )

    service.analytics_repository.get_recent_runs.return_value = [
        latest,
        previous,
    ]

    result = service.get_analytics(uuid4(), uuid4())

    assert len(result.failure_trends) == 1

    trend = result.failure_trends[0]

    assert trend.node_id == node_id
    assert trend.failure_count == 2
    assert trend.affected_runs == 2
    assert trend.latest_failure_details == "Latest assertion failure"
    assert trend.latest_failure_at == latest.created_at


def test_get_analytics_includes_collection_errors_in_failure_trends(
    service,
):
    node_id = "tests/test_user.py"

    run = make_run(
        status="error",
        report=make_report(
            collection_errors=[
                {
                    "node_id": node_id,
                    "details": "ImportError while collecting tests",
                },
            ],
        ),
    )

    service.analytics_repository.get_recent_runs.return_value = [run]

    result = service.get_analytics(uuid4(), uuid4())

    assert len(result.failure_trends) == 1
    assert result.failure_trends[0].node_id == node_id
    assert result.failure_trends[0].failure_count == 1
    assert result.failure_trends[0].affected_runs == 1


def test_get_analytics_calculates_duration_trends(service):
    run = make_run(
        status="passed",
        report=make_report(
            passed=3,
            duration=4.25,
        ),
    )

    service.analytics_repository.get_recent_runs.return_value = [run]

    result = service.get_analytics(uuid4(), uuid4())

    assert len(result.duration_trends) == 1
    assert result.duration_trends[0].test_run_id == run.id
    assert result.duration_trends[0].duration_seconds == 4.25
    assert result.duration_trends[0].passed == 3


def test_get_analytics_passes_history_limit_to_repository(service):
    service.analytics_repository.get_recent_runs.return_value = []

    service.get_analytics(uuid4(), uuid4(), limit=10)

    service.analytics_repository.get_recent_runs.assert_called_once_with(
        code_review_id=service.review_repository.get_by_id_and_connection_id.return_value.id,
        limit=10,
    )


def test_get_analytics_rejects_missing_github_connection(service):
    service.connection_repository.get_by_user_id.return_value = None

    with pytest.raises(TestAnalyticsAccessError):
        service.get_analytics(uuid4(), uuid4())

    service.review_repository.get_by_id_and_connection_id.assert_not_called()
    service.analytics_repository.get_recent_runs.assert_not_called()


def test_get_analytics_rejects_unowned_review(service):
    service.review_repository.get_by_id_and_connection_id.return_value = None

    with pytest.raises(TestAnalyticsAccessError):
        service.get_analytics(uuid4(), uuid4())

    service.analytics_repository.get_recent_runs.assert_not_called()


def test_get_analytics_rejects_invalid_history_limit(service):
    service.analytics_repository.get_recent_runs.side_effect = ValueError(
        "Invalid limit."
    )

    with pytest.raises(TestAnalyticsValidationError):
        service.get_analytics(uuid4(), uuid4(), limit=101)


def test_get_analytics_rejects_invalid_stored_report(service):
    run = make_run(report={"unexpected": "invalid report"})

    service.analytics_repository.get_recent_runs.return_value = [run]

    with pytest.raises(TestAnalyticsServiceError):
        service.get_analytics(uuid4(), uuid4())
