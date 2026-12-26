
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.pull_request import PullRequest
from app.models.repository import Repository

from app.models.code_review import CodeReview


class CodeReviewRepository:
    """Handles database operations for code reviews."""

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(
        self,
        review_id: uuid.UUID,
    ) -> CodeReview | None:
        statement = select(CodeReview).where(
            CodeReview.id == review_id
        )

        return self.db.scalar(statement)

    def get_by_pull_request_id(
        self,
        pull_request_id: uuid.UUID,
    ) -> list[CodeReview]:
        statement = (
            select(CodeReview)
            .where(
                CodeReview.pull_request_id == pull_request_id
            )
            .order_by(CodeReview.created_at.desc())
        )

        return list(self.db.scalars(statement).all())

    def get_by_connection_id(
        self,
        connection_id: uuid.UUID,
        limit: int = 50,
    ) -> list[CodeReview]:
        statement = (
            select(CodeReview)
            .join(
                PullRequest,
                CodeReview.pull_request_id == PullRequest.id,
            )
            .join(
                Repository,
                PullRequest.repository_id == Repository.id,
            )
            .where(
                Repository.github_oauth_connection_id == connection_id,
            )
            .options(
                selectinload(CodeReview.findings),
            )
            .order_by(CodeReview.created_at.desc())
            .limit(limit)
        )

        return list(self.db.scalars(statement).all())

    def create(
        self,
        pull_request_id: uuid.UUID,
        status: str = "pending",
        reviewed_head_sha: str | None = None,
    ) -> CodeReview:
        review = CodeReview(
            pull_request_id=pull_request_id,
            status=status,
            reviewed_head_sha=reviewed_head_sha,
        )

        self.db.add(review)
        self.db.flush()

        return review

    def update(
        self,
        review: CodeReview,
        **updates,
    ) -> CodeReview:
        allowed_fields = {
            "status",
            "summary",
            "model_name",
            "started_at",
            "completed_at",
            "reviewed_head_sha",
        }

        for field, value in updates.items():
            if field not in allowed_fields:
                raise ValueError(
                    f"Field cannot be updated: {field}"
                )

            setattr(review, field, value)

        self.db.flush()

        return review
    def get_by_id_and_connection_id(
        self,
        review_id: uuid.UUID,
        connection_id: uuid.UUID,
    ) -> CodeReview | None:
        statement = (
            select(CodeReview)
            .join(
                PullRequest,
                CodeReview.pull_request_id == PullRequest.id,
            )
            .join(
                Repository,
                PullRequest.repository_id == Repository.id,
            )
            .where(
                CodeReview.id == review_id,
                Repository.github_oauth_connection_id == connection_id,
            )
        )

        return self.db.scalar(statement)
