from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class TestStatistics(BaseModel):
    """Aggregated test and execution statistics."""

    __test__ = False

    model_config = ConfigDict(extra="forbid")

    total_executions: int = Field(ge=0)
    executions_with_reports: int = Field(ge=0)
    executions_without_reports: int = Field(ge=0)

    total_tests: int = Field(ge=0)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    skipped: int = Field(ge=0)
    errors: int = Field(ge=0)

    pass_rate_percent: float = Field(ge=0, le=100)
    failure_rate_percent: float = Field(ge=0, le=100)


class TestRunComparison(BaseModel):
    """Compares the latest two executions with available reports."""

    __test__ = False

    model_config = ConfigDict(extra="forbid")

    latest_run_id: UUID
    previous_run_id: UUID | None = None

    latest_status: str
    previous_status: str | None = None

    latest_pass_rate_percent: float = Field(ge=0, le=100)
    previous_pass_rate_percent: float | None = Field(
        default=None,
        ge=0,
        le=100,
    )

    pass_rate_change_percentage_points: float | None = None

    latest_duration_seconds: float = Field(ge=0)
    previous_duration_seconds: float | None = Field(
        default=None,
        ge=0,
    )
    duration_change_seconds: float | None = None


class TestFailureTrend(BaseModel):
    """Tracks repeated failures of an individual test across executions."""

    __test__ = False

    model_config = ConfigDict(extra="forbid")

    node_id: str = Field(min_length=1, max_length=2000)
    failure_count: int = Field(ge=1)
    affected_runs: int = Field(ge=1)
    latest_failure_at: datetime
    latest_failure_details: str | None = Field(
        default=None,
        max_length=50000,
    )


class TestDurationTrend(BaseModel):
    """Represents test execution duration for one historical run."""

    __test__ = False

    model_config = ConfigDict(extra="forbid")

    test_run_id: UUID
    created_at: datetime
    status: str

    duration_seconds: float = Field(ge=0)

    total_tests: int = Field(ge=0)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    skipped: int = Field(ge=0)
    errors: int = Field(ge=0)


class TestAnalyticsResponse(BaseModel):
    """Complete analytics response for a code review."""

    __test__ = False

    model_config = ConfigDict(extra="forbid")

    code_review_id: UUID
    statistics: TestStatistics
    comparison: TestRunComparison | None = None
    failure_trends: list[TestFailureTrend] = Field(
        default_factory=list
    )
    duration_trends: list[TestDurationTrend] = Field(
        default_factory=list
    )
