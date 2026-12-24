
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.review_finding import ReviewFinding


class ReviewFindingRepository:
    """Handles database operations for review findings."""

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(
        self,
        finding_id: uuid.UUID,
    ) -> ReviewFinding | None:
        statement = select(ReviewFinding).where(
            ReviewFinding.id == finding_id
        )

        return self.db.scalar(statement)

    def get_by_code_review_id(
        self,
        code_review_id: uuid.UUID,
    ) -> list[ReviewFinding]:
        statement = (
            select(ReviewFinding)
            .where(
                ReviewFinding.code_review_id == code_review_id
            )
            .order_by(ReviewFinding.start_line.asc())
        )

        return list(self.db.scalars(statement).all())

    def create(
        self,
        code_review_id: uuid.UUID,
        category: str,
        severity: str,
        title: str,
        description: str,
        file_path: str,
        start_line: int,
        end_line: int | None = None,
    ) -> ReviewFinding:
        finding = ReviewFinding(
            code_review_id=code_review_id,
            category=category,
            severity=severity,
            title=title,
            description=description,
            file_path=file_path,
            start_line=start_line,
            end_line=end_line,
        )

        self.db.add(finding)
        self.db.flush()

        return finding

    def create_many(
        self,
        code_review_id: uuid.UUID,
        findings: list[dict],
    ) -> list[ReviewFinding]:
        created_findings = []

        for finding_data in findings:
            finding = self.create(
                code_review_id=code_review_id,
                **finding_data,
            )

            created_findings.append(finding)

        return created_findings
