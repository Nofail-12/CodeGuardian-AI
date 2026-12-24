
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class TestCaseReport(BaseModel):
    """Structured result for an individual pytest test."""
    __test__ = False

    model_config = ConfigDict(extra="forbid")

    node_id: str = Field(min_length=1, max_length=2000)
    outcome: Literal["passed", "failed", "skipped", "error"]
    duration_seconds: float = Field(default=0.0, ge=0)
    failure_details: str | None = Field(
        default=None,
        max_length=50000,
    )

class TestCollectionError(BaseModel):
    """Represents a test collection failure."""

    __test__ = False

    model_config = ConfigDict(extra="forbid")

    node_id: str = Field(min_length=1, max_length=2000)
    details: str = Field(min_length=1, max_length=50000)


class TestExecutionReport(BaseModel):
    """Structured summary of a complete pytest execution."""
    __test__ = False

    model_config = ConfigDict(extra="forbid")

    total_tests: int = Field(default=0, ge=0)
    passed: int = Field(default=0, ge=0)
    failed: int = Field(default=0, ge=0)
    skipped: int = Field(default=0, ge=0)
    errors: int = Field(default=0, ge=0)

    duration_seconds: float = Field(default=0.0, ge=0)

    tests: list[TestCaseReport] = Field(default_factory=list)

    timed_out: bool = False
    output_truncated: bool = False
    collection_errors: list[TestCollectionError] = Field(
        default_factory=list
    )
