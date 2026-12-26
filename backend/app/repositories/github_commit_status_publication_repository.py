
import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.github_commit_status_publication import (
    GitHubCommitStatusPublication,
)


class GitHubCommitStatusPublicationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_request(
        self,
        *,
        code_review_id: uuid.UUID,
        reviewed_head_sha: str,
        context: str,
        published_state: str,
        request_hash: str,
    ) -> GitHubCommitStatusPublication | None:
        statement = select(
            GitHubCommitStatusPublication
        ).where(
            GitHubCommitStatusPublication.code_review_id
            == code_review_id,
            GitHubCommitStatusPublication.reviewed_head_sha
            == reviewed_head_sha,
            GitHubCommitStatusPublication.context == context,
            GitHubCommitStatusPublication.published_state
            == published_state,
            GitHubCommitStatusPublication.request_hash == request_hash,
        )

        return self.db.scalar(statement)

    def get_by_id(
        self,
        publication_id: uuid.UUID,
    ) -> GitHubCommitStatusPublication | None:
        return self.db.get(
            GitHubCommitStatusPublication,
            publication_id,
        )

    def get_latest_for_review(
        self,
        code_review_id: uuid.UUID,
    ) -> GitHubCommitStatusPublication | None:
        statement = (
            select(GitHubCommitStatusPublication)
            .where(
                GitHubCommitStatusPublication.code_review_id
                == code_review_id
            )
            .order_by(
                GitHubCommitStatusPublication.created_at.desc(),
                GitHubCommitStatusPublication.id.desc(),
            )
            .limit(1)
        )

        return self.db.scalar(statement)

    def create(
        self,
        *,
        code_review_id: uuid.UUID,
        reviewed_head_sha: str,
        context: str,
        published_state: str,
        description: str,
        target_url: str | None,
        request_hash: str,
    ) -> GitHubCommitStatusPublication:
        publication = GitHubCommitStatusPublication(
            code_review_id=code_review_id,
            reviewed_head_sha=reviewed_head_sha,
            context=context,
            published_state=published_state,
            description=description,
            target_url=target_url,
            request_hash=request_hash,
        )

        self.db.add(publication)
        self.db.flush()

        return publication

    def update(
        self,
        publication: GitHubCommitStatusPublication,
        **fields,
    ) -> GitHubCommitStatusPublication:
        allowed_fields = {
            "status",
            "github_status_id",
            "github_status_url",
            "attempt_count",
            "submission_started_at",
            "completed_at",
        }

        invalid_fields = set(fields) - allowed_fields

        if invalid_fields:
            raise ValueError(
                "Unsupported publication fields: "
                f"{sorted(invalid_fields)}"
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
            update(GitHubCommitStatusPublication)
            .where(
                GitHubCommitStatusPublication.id == publication_id,
                GitHubCommitStatusPublication.status == "pending",
            )
            .values(
                status="publishing",
                attempt_count=(
                    GitHubCommitStatusPublication.attempt_count + 1
                ),
                submission_started_at=submission_started_at,
            )
        )

        result = self.db.execute(statement)
        self.db.flush()

        return result.rowcount == 1
