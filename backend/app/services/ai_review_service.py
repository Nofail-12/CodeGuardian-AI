
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.code_review import CodeReview
from app.repositories.code_review_repository import (
    CodeReviewRepository,
)
from app.repositories.review_finding_repository import (
    ReviewFindingRepository,
)
from app.services.ai_diff_preprocessor import AIDiffPreprocessor
from app.services.ai_finding_validator import AIFindingValidator
from app.services.ai_review_prompt import AIReviewPromptBuilder
from app.services.gemini_provider import GeminiProvider
from app.services.pull_request_diff_service import (
    PullRequestDiffService,
)

from app.services.github_commit_status_publishing_service import (
    GitHubCommitStatusPublishingService,
)

import logging

logger = logging.getLogger(__name__)


class AIReviewServiceError(Exception):
    """Base exception for AI review orchestration failures."""

class AIReviewAccessError(AIReviewServiceError):
    """Raised when a user cannot access the requested pull request."""


class AIReviewService:
    """Orchestrates AI-powered pull request code reviews."""

    def __init__(
        self,
        db: Session,
        *,
        diff_service=None,
        provider=None,
        status_publisher=None,
    ):
        self.db = db

        self.diff_service = (
            diff_service
            if diff_service is not None
            else PullRequestDiffService(db)
        )

        self.provider = provider
        self.status_publisher = (
            status_publisher
            if status_publisher is not None
            else GitHubCommitStatusPublishingService(db)
        )

        self.review_repository = CodeReviewRepository(db)
        self.finding_repository = ReviewFindingRepository(db)

    async def _publish_status_safely(
        self,
        user_id: UUID,
        review_id: UUID,
    ) -> None:
        """Publish a GitHub status without interrupting the AI review workflow."""

        try:
            await self.status_publisher.publish_status(
                user_id=user_id,
                review_id=review_id,
            )
        except Exception:
            self.db.rollback()
            logger.exception(
                "Unable to publish GitHub commit status for review %s",
                review_id,
            )

    async def review_pull_request(
        self,
        user_id: UUID,
        pull_request_id: UUID,
    ) -> CodeReview:
        """Analyze a pull request and persist its validated review."""

        # 1. Retrieve the pull request diff.
        try:
            diff = await self.diff_service.get_pull_request_diff(
                user_id=user_id,
                pull_request_id=pull_request_id,
            )
        except ValueError as exc:
            raise AIReviewAccessError(
                "Pull request not found or access denied."
            ) from exc

        # 2. Create and persist an in-progress review.
        review = self.review_repository.create(
            pull_request_id=pull_request_id,
            status="in_progress",
            reviewed_head_sha=diff["head_sha"],
        )

        self.review_repository.update(
            review,
            started_at=datetime.now(timezone.utc),
        )

        self.db.commit()

        await self._publish_status_safely(
            user_id=user_id,
            review_id=review.id,
        )

        try:
            # 3. Validate, limit and redact changed files.
            preprocessing_result = AIDiffPreprocessor.preprocess(
                diff["files"]
            )

            if not preprocessing_result.files:
                raise AIReviewServiceError(
                    "No analyzable text patches are available."
                )

            # 4. Initialize the provider.
            provider = (
                self.provider
                if self.provider is not None
                else GeminiProvider()
            )

            model_name = provider.model_name

            self.review_repository.update(
                review,
                model_name=model_name,
            )

            # 5. Build a prompt containing redacted patches only.
            prompt = AIReviewPromptBuilder.build(
                repository=diff["repository"],
                pull_request_number=diff["pr_number"],
                pull_request_title=diff["title"],
                base_sha=diff["base_sha"],
                head_sha=diff["head_sha"],
                files=preprocessing_result.files,
            )

            # 6. Request the AI review.
            try:
                ai_response = await provider.generate_review(prompt)
            except Exception:
                logger.exception(
                    "Gemini review generation failed for pull request %s",
                    pull_request_id,
                )
                raise

            # 7. Verify findings against original GitHub patches.
            validated_response = AIFindingValidator.validate(
                review=ai_response,
                processed_files=preprocessing_result.files,
            )

            # 8. Persist validated findings.
            findings = [
                finding.model_dump()
                for finding in validated_response.findings
            ]

            self.finding_repository.create_many(
                code_review_id=review.id,
                findings=findings,
            )

            # 9. Complete the review.
            self.review_repository.update(
                review,
                status="completed",
                summary=validated_response.summary,
                model_name=model_name,
                completed_at=datetime.now(timezone.utc),
            )

            self.db.commit()
            self.db.refresh(review)

            await self._publish_status_safely(
                user_id=user_id,
                review_id=review.id,
            )

            return review

        except Exception:
            # Remove any uncommitted findings or updates.
            self.db.rollback()

            # Preserve the review record and mark it as failed.
            try:
                failed_review = self.review_repository.get_by_id(
                    review.id
                )

                if failed_review is not None:
                    self.review_repository.update(
                        failed_review,
                        status="failed",
                        completed_at=datetime.now(timezone.utc),
                    )

                    self.db.commit()

                    await self._publish_status_safely(
                        user_id=user_id,
                        review_id=review.id,
                    )

            except Exception:
                self.db.rollback()

            raise
