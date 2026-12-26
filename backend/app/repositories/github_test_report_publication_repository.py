
import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.github_test_report_publication import (
    GitHubTestReportPublication,
)


class GitHubTestReportPublicationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_by_test_run_id(
        self,
        test_run_id: uuid.UUID,
    ) -> GitHubTestReportPublication | None:
        statement = select(GitHubTestReportPublication).where(
            GitHubTestReportPublication.test_run_id == test_run_id
        )
        return self.db.scalar(statement)

    def get_by_id(
        self,
        publication_id: uuid.UUID,
    ) -> GitHubTestReportPublication | None:
        return self.db.get(GitHubTestReportPublication, publication_id)

    def create(
        self,
        *,
        test_run_id: uuid.UUID,
        request_hash: str,
    ) -> GitHubTestReportPublication:
        publication = GitHubTestReportPublication(
            test_run_id=test_run_id,
            request_hash=request_hash,
        )

        self.db.add(publication)
        self.db.flush()

        return publication

    def update(
        self,
        publication: GitHubTestReportPublication,
        **fields,
    ) -> GitHubTestReportPublication:
        allowed_fields = {
            "status",
            "github_comment_id",
            "html_url",
            "request_hash",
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
            update(GitHubTestReportPublication)
            .where(
                GitHubTestReportPublication.id == publication_id,
                GitHubTestReportPublication.status == "pending",
            )
            .values(
                status="publishing",
                attempt_count=(
                    GitHubTestReportPublication.attempt_count + 1
                ),
                submission_started_at=submission_started_at,
            )
        )

        result = self.db.execute(statement)
        self.db.flush()

        return result.rowcount == 1

    def claim_for_updating(
        self,
        publication_id: uuid.UUID,
        *,
        request_hash: str,
        submission_started_at,
    ) -> bool:
        statement = (
            update(GitHubTestReportPublication)
            .where(
                GitHubTestReportPublication.id == publication_id,
                GitHubTestReportPublication.status == "submitted",
                GitHubTestReportPublication.github_comment_id.is_not(None),
            )
            .values(
                status="publishing",
                request_hash=request_hash,
                attempt_count=(
                    GitHubTestReportPublication.attempt_count + 1
                ),
                submission_started_at=submission_started_at,
                completed_at=None,
            )
        )

        result = self.db.execute(statement)
        self.db.flush()

        return result.rowcount == 1