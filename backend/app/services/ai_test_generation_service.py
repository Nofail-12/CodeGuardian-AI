from dataclasses import dataclass
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.generated_test import GeneratedTest
from app.repositories.code_review_repository import (
    CodeReviewRepository,
)
from app.repositories.generated_test_repository import (
    GeneratedTestRepository,
)
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)
from app.services.ai_diff_preprocessor import AIDiffPreprocessor
from app.services.ai_test_generation_prompt import (
    AITestGenerationPromptBuilder,
)
from app.services.generated_test_validator import (
    GeneratedTestValidator,
)
from app.services.gemini_provider import GeminiProvider
from app.services.pull_request_diff_service import (
    PullRequestDiffService,
)


class AITestGenerationServiceError(Exception):
    """Base exception for AI test-generation failures."""


class AITestGenerationAccessError(AITestGenerationServiceError):
    """Raised when a user cannot access the requested code review."""


class AITestGenerationValidationError(AITestGenerationServiceError):
    """Raised when generated tests fail validation."""


@dataclass(frozen=True)
class AITestGenerationResult:
    """Result of generating tests for an existing code review."""

    review_id: UUID
    summary: str
    model_name: str
    generated_tests: list[GeneratedTest]


class AITestGenerationService:
    """Orchestrates AI-powered pytest generation."""

    def __init__(
        self,
        db: Session,
        *,
        diff_service=None,
        provider=None,
    ):
        self.db = db

        self.diff_service = (
            diff_service
            if diff_service is not None
            else PullRequestDiffService(db)
        )

        self.provider = provider

        self.review_repository = CodeReviewRepository(db)
        self.generated_test_repository = GeneratedTestRepository(db)
        self.connection_repository = (
            GitHubOAuthConnectionRepository(db)
        )

        self.validator = GeneratedTestValidator()

    
    async def generate_tests(
        self,
        user_id: UUID,
        review_id: UUID,
    ) -> AITestGenerationResult:
        """Generate, validate and persist tests for an owned code review."""

        # 1. Verify the user's GitHub connection.
        connection = self.connection_repository.get_by_user_id(
            user_id
        )

        if connection is None:
            raise AITestGenerationAccessError(
                "GitHub connection not found."
            )

        # 2. Verify ownership of the code review.
        review = self.review_repository.get_by_id_and_connection_id(
            review_id=review_id,
            connection_id=connection.id,
        )

        if review is None:
            raise AITestGenerationAccessError(
                "Code review not found or access denied."
            )

        # 3. Retrieve the associated pull request diff.
        try:
            diff = await self.diff_service.get_pull_request_diff(
                user_id=user_id,
                pull_request_id=review.pull_request_id,
            )
        except ValueError as exc:
            raise AITestGenerationAccessError(
                "Pull request not found or access denied."
            ) from exc

        try:
            # 4. Preprocess diffs and redact detected secrets.
            preprocessing_result = AIDiffPreprocessor().preprocess(
                diff["files"]
            )

            if not preprocessing_result.files:
                raise AITestGenerationServiceError(
                    "No analyzable text patches are available."
                )

            # 5. Build the AI prompt.
            prompt = AITestGenerationPromptBuilder().build(
                repository=diff["repository"],
                pull_request_number=diff["pr_number"],
                pull_request_title=diff["title"],
                base_sha=diff["base_sha"],
                head_sha=diff["head_sha"],
                files=preprocessing_result.files,
            )

            # 6. Initialize Gemini provider if necessary.
            if self.provider is None:
                self.provider = GeminiProvider()

            # 7. Generate unit tests.
            ai_response = await self.provider.generate_tests(prompt)

            # 8. Validate the complete batch.
            validation_result = self.validator.validate_batch(
                ai_response.tests
            )

            if not validation_result.is_valid:
                raise AITestGenerationValidationError(
                    "; ".join(validation_result.errors)
                )

            # 9. Persist the complete validated batch.
            generated_tests = self.generated_test_repository.create_many(
                code_review_id=review.id,
                tests=[
                    test.model_dump()
                    for test in ai_response.tests
                ],
            )

            # 10. Commit only after every test has been persisted.
            self.db.commit()

            return AITestGenerationResult(
                review_id=review.id,
                summary=ai_response.summary,
                model_name=self.provider.model_name,
                generated_tests=generated_tests,
            )

        except Exception:
            self.db.rollback()
            raise
