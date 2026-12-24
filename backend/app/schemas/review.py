
from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ReviewFindingResponse(BaseModel):
    """Public API representation of a validated review finding."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    category: Literal[
        "bug",
        "security",
        "performance",
        "code_quality",
    ]
    severity: Literal[
        "critical",
        "high",
        "medium",
        "low",
    ]
    title: str
    description: str
    file_path: str
    start_line: int
    end_line: int | None


class CodeReviewResponse(BaseModel):
    """Public API representation of a code review."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    pull_request_id: UUID
    status: Literal[
        "pending",
        "in_progress",
        "completed",
        "failed",
    ]
    summary: str | None
    model_name: str | None
    started_at: datetime | None
    completed_at: datetime | None
    created_at: datetime
    findings: list[ReviewFindingResponse]
