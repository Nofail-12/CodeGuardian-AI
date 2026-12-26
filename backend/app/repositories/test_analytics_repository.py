import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.test_run import TestRun


class TestRunAnalyticsRepository:
    __test__ = False
    """Retrieves bounded execution history for test analytics."""

    DEFAULT_HISTORY_LIMIT = 30
    MAX_HISTORY_LIMIT = 100

    def __init__(self, db: Session):
        self.db = db

    def get_recent_runs(
        self,
        code_review_id: uuid.UUID,
        limit: int = DEFAULT_HISTORY_LIMIT,
    ) -> list[TestRun]:
        if isinstance(limit, bool) or not isinstance(limit, int):
            raise ValueError("History limit must be an integer.")

        if not 1 <= limit <= self.MAX_HISTORY_LIMIT:
            raise ValueError(
                f"History limit must be between 1 and "
                f"{self.MAX_HISTORY_LIMIT}."
            )

        statement = (
            select(TestRun)
            .where(TestRun.code_review_id == code_review_id)
            .order_by(
                TestRun.created_at.desc(),
                TestRun.id.desc(),
            )
            .limit(limit)
        )

        return list(self.db.scalars(statement).all())
