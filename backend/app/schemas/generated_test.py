
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class GeneratedTestResponse(BaseModel):
    """Public API representation of an AI-generated test."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    code_review_id: UUID
    file_path: str
    test_code: str
    status: str
