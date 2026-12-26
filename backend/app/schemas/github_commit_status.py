
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class GitHubCommitStatusPublicationResponse(BaseModel):
    """Response returned after publishing a GitHub commit status."""

    model_config = ConfigDict(from_attributes=True)

    publication_id: UUID
    status: str
    github_status_id: int | None = None
    github_status_url: str | None = Field(default=None)
