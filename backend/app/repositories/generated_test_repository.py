
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.generated_test import GeneratedTest


class GeneratedTestRepository:
    """Handles database operations for generated tests."""

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(
        self,
        generated_test_id: uuid.UUID,
    ) -> GeneratedTest | None:
        statement = select(GeneratedTest).where(
            GeneratedTest.id == generated_test_id
        )

        return self.db.scalar(statement)

    def get_by_code_review_id(
        self,
        code_review_id: uuid.UUID,
    ) -> list[GeneratedTest]:
        statement = (
            select(GeneratedTest)
            .where(
                GeneratedTest.code_review_id == code_review_id
            )
            .order_by(GeneratedTest.file_path.asc())
        )

        return list(self.db.scalars(statement).all())

    def create(
        self,
        code_review_id: uuid.UUID,
        file_path: str,
        test_code: str,
        status: str = "generated",
    ) -> GeneratedTest:
        generated_test = GeneratedTest(
            code_review_id=code_review_id,
            file_path=file_path,
            test_code=test_code,
            status=status,
        )

        self.db.add(generated_test)
        self.db.flush()

        return generated_test

    def create_many(
        self,
        code_review_id: uuid.UUID,
        tests: list[dict],
    ) -> list[GeneratedTest]:
        created_tests = []

        for test_data in tests:
            generated_test = self.create(
                code_review_id=code_review_id,
                **test_data,
            )

            created_tests.append(generated_test)

        return created_tests

    def delete(
        self,
        generated_test: GeneratedTest,
    ) -> None:
        self.db.delete(generated_test)
        self.db.flush()
