
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.schemas.test_execution_report import TestExecutionReport


class TestRunResponse(BaseModel):
    """API response representing a test execution run."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code_review_id: UUID
    status: str
    exit_code: int | None
    execution_summary: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    report: TestExecutionReport | None = None
