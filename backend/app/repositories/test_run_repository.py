
import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.test_run import TestRun


class TestRunRepository:
    __test__ = False
    """Handles database operations for test executions."""

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(
        self,
        test_run_id: uuid.UUID,
    ) -> TestRun | None:
        statement = select(TestRun).where(
            TestRun.id == test_run_id
        )

        return self.db.scalar(statement)

    def get_by_code_review_id(
        self,
        code_review_id: uuid.UUID,
    ) -> list[TestRun]:
        statement = (
            select(TestRun)
            .where(TestRun.code_review_id == code_review_id)
            .order_by(TestRun.created_at.desc())
        )

        return list(self.db.scalars(statement).all())

    def create(
        self,
        code_review_id: uuid.UUID,
        status: str = "pending",
    ) -> TestRun:
        test_run = TestRun(
            code_review_id=code_review_id,
            status=status,
        )

        self.db.add(test_run)
        self.db.flush()

        return test_run

    def update(
        self,
        test_run: TestRun,
        *,
        status: str | None = None,
        exit_code: int | None = None,
        execution_summary: str | None = None,
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
        report: dict | None = None,
    ) -> TestRun:
        if status is not None:
            test_run.status = status

        if exit_code is not None:
            test_run.exit_code = exit_code

        if execution_summary is not None:
            test_run.execution_summary = execution_summary

        if started_at is not None:
            test_run.started_at = started_at

        if completed_at is not None:
            test_run.completed_at = completed_at

        if report is not None:
            test_run.report = report

        self.db.flush()

        return test_run
