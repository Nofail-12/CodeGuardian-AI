import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.github_review_publication import GitHubReviewPublication


class GitHubReviewPublicationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_code_review_id(
        self,
        code_review_id: uuid.UUID,
    ) -> GitHubReviewPublication | None:
        statement = select(GitHubReviewPublication).where(
            GitHubReviewPublication.code_review_id == code_review_id
        )
        return self.db.scalar(statement)

    def get_by_id(
        self,
        publication_id: uuid.UUID,
    ) -> GitHubReviewPublication | None:
        return self.db.get(GitHubReviewPublication, publication_id)

    def create(
        self,
        *,
        code_review_id: uuid.UUID,
        reviewed_head_sha: str,
        request_hash: str,
    ) -> GitHubReviewPublication:
        publication = GitHubReviewPublication(
            code_review_id=code_review_id,
            reviewed_head_sha=reviewed_head_sha,
            request_hash=request_hash,
        )

        self.db.add(publication)
        self.db.flush()

        return publication

    def update(
        self,
        publication: GitHubReviewPublication,
        **fields,
    ) -> GitHubReviewPublication:
        allowed_fields = {
            "status",
            "github_review_id",
            "html_url",
            "attempt_count",
            "submission_started_at",
            "completed_at",
        }

        invalid_fields = set(fields) - allowed_fields
        if invalid_fields:
            raise ValueError(
                f"Unsupported publication fields: {sorted(invalid_fields)}"
            )

        for field, value in fields.items():
            setattr(publication, field, value)

        self.db.flush()

        return publication

    def claim_for_publishing(
        self,
        publication_id: uuid.UUID,
        *,
        submission_started_at,
    ) -> bool:
        statement = (
            update(GitHubReviewPublication)
            .where(
                GitHubReviewPublication.id == publication_id,
                GitHubReviewPublication.status == "pending",
            )
            .values(
                status="publishing",
                attempt_count=GitHubReviewPublication.attempt_count + 1,
                submission_started_at=submission_started_at,
            )
        )

        result = self.db.execute(statement)
        self.db.flush()

        return result.rowcount == 1