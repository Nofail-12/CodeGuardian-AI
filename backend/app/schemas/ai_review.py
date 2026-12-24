
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator


class ReviewFindingInput(BaseModel):
    """Validated structure for one AI-generated code review finding."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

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

    title: str = Field(min_length=1, max_length=255)
    description: str = Field(min_length=1)
    file_path: str = Field(min_length=1, max_length=1000)

    start_line: StrictInt = Field(gt=0)
    end_line: StrictInt | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_line_range(self):
        if (
            self.end_line is not None
            and self.end_line < self.start_line
        ):
            raise ValueError(
                "end_line cannot be smaller than start_line."
            )

        return self


class AIReviewResponse(BaseModel):
    """Structured response returned by the AI review provider."""

    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=10000)

    findings: list[ReviewFindingInput] = Field(max_length=100)
