
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    model_validator,
)


class GitHubReviewComment(BaseModel):
    """Validated inline comment for a GitHub pull request review."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    path: str = Field(min_length=1, max_length=1000)
    body: str = Field(min_length=1, max_length=65536)

    line: StrictInt = Field(gt=0)
    side: Literal["RIGHT"] = "RIGHT"

    start_line: StrictInt | None = Field(
        default=None,
        gt=0,
    )
    start_side: Literal["RIGHT"] | None = None

    @model_validator(mode="after")
    def validate_comment_range(self):
        if (self.start_line is None) != (self.start_side is None):
            raise ValueError(
                "start_line and start_side must be provided together."
            )

        if (
            self.start_line is not None
            and self.start_line >= self.line
        ):
            raise ValueError(
                "start_line must be smaller than line."
            )

        return self


class GitHubReviewRequest(BaseModel):
    """Validated request for publishing a GitHub pull request review."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    commit_id: str = Field(
        min_length=40,
        max_length=40,
        pattern=r"^[0-9a-fA-F]{40}$",
    )

    body: str = Field(
        min_length=1,
        max_length=10000,
    )

    event: Literal[
        "COMMENT",
        "APPROVE",
        "REQUEST_CHANGES",
    ] = "COMMENT"

    comments: list[GitHubReviewComment] = Field(
        default_factory=list,
        max_length=100,
    )
