from collections import defaultdict
from uuid import UUID

from sqlalchemy.orm import Session
from pydantic import ValidationError

from app.repositories.code_review_repository import CodeReviewRepository
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)
from app.repositories.test_analytics_repository import (
    TestRunAnalyticsRepository,
)
from app.schemas.test_analytics import (
    TestAnalyticsResponse,
    TestDurationTrend,
    TestFailureTrend,
    TestRunComparison,
    TestStatistics,
)
from app.schemas.test_execution_report import TestExecutionReport


class TestAnalyticsServiceError(Exception):
    """Raised when test analytics cannot be generated."""

    __test__ = False


class TestAnalyticsAccessError(Exception):
    """Raised when the user cannot access the requested review."""

    __test__ = False


class TestAnalyticsValidationError(Exception):
    """Raised when analytics input is invalid."""

    __test__ = False


class TestAnalyticsService:
    """Calculate historical analytics for an owned code review."""

    __test__ = False

    DEFAULT_HISTORY_LIMIT = 30

    def __init__(
        self,
        db: Session,
        *,
        analytics_repository=None,
    ):
        self.db = db

        self.connection_repository = (
            GitHubOAuthConnectionRepository(db)
        )
        self.review_repository = CodeReviewRepository(db)

        self.analytics_repository = (
            analytics_repository
            if analytics_repository is not None
            else TestRunAnalyticsRepository(db)
        )

    def get_analytics(
        self,
        user_id: UUID,
        review_id: UUID,
        limit: int = DEFAULT_HISTORY_LIMIT,
    ) -> TestAnalyticsResponse:
        """Generate analytics from recent executions of an owned review."""

        connection = self.connection_repository.get_by_user_id(
            user_id
        )

        if connection is None:
            raise TestAnalyticsAccessError(
                "GitHub connection not found."
            )

        review = (
            self.review_repository.get_by_id_and_connection_id(
                review_id=review_id,
                connection_id=connection.id,
            )
        )

        if review is None:
            raise TestAnalyticsAccessError(
                "Code review not found or access denied."
            )

        try:
            runs = self.analytics_repository.get_recent_runs(
                code_review_id=review.id,
                limit=limit,
            )
        except ValueError as exc:
            raise TestAnalyticsValidationError(
                "Invalid analytics history limit."
            ) from exc

        try:
            reported_runs = [
                (run, TestExecutionReport.model_validate(run.report))
                for run in runs
                if run.report is not None
            ]

            statistics = self._calculate_statistics(
                runs,
                reported_runs,
            )

            comparison = self._calculate_comparison(
                reported_runs
            )

            failure_trends = self._calculate_failure_trends(
                reported_runs
            )

            duration_trends = self._calculate_duration_trends(
                reported_runs
            )

            return TestAnalyticsResponse(
                code_review_id=review.id,
                statistics=statistics,
                comparison=comparison,
                failure_trends=failure_trends,
                duration_trends=duration_trends,
            )

        except ValidationError as exc:
            raise TestAnalyticsServiceError(
                "Stored test execution reports contain invalid data."
            ) from exc

    @staticmethod
    def _calculate_statistics(runs, reported_runs):
        total_tests = 0
        passed = 0
        failed = 0
        skipped = 0
        errors = 0

        for _, report in reported_runs:
            total_tests += report.total_tests
            passed += report.passed
            failed += report.failed
            skipped += report.skipped
            errors += report.errors

        pass_rate = (
            passed / total_tests * 100
            if total_tests
            else 0.0
        )

        failure_rate = (
            failed / total_tests * 100
            if total_tests
            else 0.0
        )

        return TestStatistics(
            total_executions=len(runs),
            executions_with_reports=len(reported_runs),
            executions_without_reports=(
                len(runs) - len(reported_runs)
            ),
            total_tests=total_tests,
            passed=passed,
            failed=failed,
            skipped=skipped,
            errors=errors,
            pass_rate_percent=round(pass_rate, 2),
            failure_rate_percent=round(failure_rate, 2),
        )

    @staticmethod
    def _calculate_comparison(reported_runs):
        if not reported_runs:
            return None

        latest_run, latest_report = reported_runs[0]

        latest_pass_rate = (
            latest_report.passed / latest_report.total_tests * 100
            if latest_report.total_tests
            else 0.0
        )

        if len(reported_runs) < 2:
            return TestRunComparison(
                latest_run_id=latest_run.id,
                latest_status=latest_run.status,
                latest_pass_rate_percent=round(
                    latest_pass_rate,
                    2,
                ),
                latest_duration_seconds=(
                    latest_report.duration_seconds
                ),
            )

        previous_run, previous_report = reported_runs[1]

        previous_pass_rate = (
            previous_report.passed / previous_report.total_tests * 100
            if previous_report.total_tests
            else 0.0
        )

        return TestRunComparison(
            latest_run_id=latest_run.id,
            previous_run_id=previous_run.id,
            latest_status=latest_run.status,
            previous_status=previous_run.status,
            latest_pass_rate_percent=round(
                latest_pass_rate,
                2,
            ),
            previous_pass_rate_percent=round(
                previous_pass_rate,
                2,
            ),
            pass_rate_change_percentage_points=round(
                latest_pass_rate - previous_pass_rate,
                2,
            ),
            latest_duration_seconds=(
                latest_report.duration_seconds
            ),
            previous_duration_seconds=(
                previous_report.duration_seconds
            ),
            duration_change_seconds=round(
                latest_report.duration_seconds
                - previous_report.duration_seconds,
                4,
            ),
        )

    @staticmethod
    def _calculate_failure_trends(reported_runs):
        failures = defaultdict(
            lambda: {
                "failure_count": 0,
                "affected_run_ids": set(),
                "latest_failure_at": None,
                "latest_failure_details": None,
            }
        )

        for run, report in reported_runs:
            for test in report.tests:
                if test.outcome not in {"failed", "error"}:
                    continue

                failure = failures[test.node_id]

                failure["failure_count"] += 1
                failure["affected_run_ids"].add(run.id)

                if (
                    failure["latest_failure_at"] is None
                    or run.created_at > failure["latest_failure_at"]
                ):
                    failure["latest_failure_at"] = run.created_at
                    failure["latest_failure_details"] = (
                        test.failure_details
                    )

            for collection_error in report.collection_errors:
                failure = failures[collection_error.node_id]

                failure["failure_count"] += 1
                failure["affected_run_ids"].add(run.id)

                if (
                    failure["latest_failure_at"] is None
                    or run.created_at > failure["latest_failure_at"]
                ):
                    failure["latest_failure_at"] = run.created_at
                    failure["latest_failure_details"] = (
                        collection_error.details
                    )

        trends = [
            TestFailureTrend(
                node_id=node_id,
                failure_count=data["failure_count"],
                affected_runs=len(data["affected_run_ids"]),
                latest_failure_at=data["latest_failure_at"],
                latest_failure_details=data["latest_failure_details"],
            )
            for node_id, data in failures.items()
        ]

        return sorted(
            trends,
            key=lambda item: (
                -item.failure_count,
                -item.affected_runs,
                item.node_id,
            ),
        )

    @staticmethod
    def _calculate_duration_trends(reported_runs):
        return [
            TestDurationTrend(
                test_run_id=run.id,
                created_at=run.created_at,
                status=run.status,
                duration_seconds=report.duration_seconds,
                total_tests=report.total_tests,
                passed=report.passed,
                failed=report.failed,
                skipped=report.skipped,
                errors=report.errors,
            )
            for run, report in reported_runs
        ]
