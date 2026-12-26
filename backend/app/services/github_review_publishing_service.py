from uuid import UUID

import re

from pydantic import ValidationError
from datetime import datetime, timezone
from sqlalchemy.orm import Session

import httpx

from app.core.github_token_encryption import decrypt_github_token
from app.services.github_oauth_service import GitHubOAuthService

from app.schemas.github_review import GitHubReviewRequest

import hashlib
import json
from sqlalchemy.exc import IntegrityError

from app.schemas.ai_review import AIReviewResponse
from app.services.ai_diff_preprocessor import AIDiffPreprocessor
from app.services.github_review_comment_mapper import (
    GitHubReviewCommentMapper,
)

from app.repositories.code_review_repository import (
    CodeReviewRepository,
)
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)
from app.repositories.review_finding_repository import (
    ReviewFindingRepository,
)
from app.services.pull_request_diff_service import (
    PullRequestDiffService,
)

from app.repositories.github_review_publication_repository import (
    GitHubReviewPublicationRepository,
)


class GitHubReviewPublishingServiceError(Exception):
    """Base exception for GitHub review publishing failures."""


class GitHubReviewPublishingAccessError(
    GitHubReviewPublishingServiceError
):
    """Raised when a user cannot access the requested review."""


class GitHubReviewPublishingValidationError(
    GitHubReviewPublishingServiceError
):
    """Raised when a review cannot safely be published."""


class GitHubReviewPublishingService:
    """Publish completed AI code reviews to GitHub pull requests."""

    def __init__(
        self,
        db: Session,
        *,
        diff_service=None,
        github_service=None,
    ):
        self.db = db

        self.diff_service = (
            diff_service
            if diff_service is not None
            else PullRequestDiffService(db)
        )

        self.github_service = github_service

        self.publication_repository = GitHubReviewPublicationRepository(db)

        self.review_repository = CodeReviewRepository(db)
        self.finding_repository = ReviewFindingRepository(db)
        self.connection_repository = (
            GitHubOAuthConnectionRepository(db)
        )

    def _get_owned_completed_review(
        self,
        user_id: UUID,
        review_id: UUID,
    ):
        """Retrieve a completed review belonging to the user."""

        connection = self.connection_repository.get_by_user_id(
            user_id
        )

        if connection is None:
            raise GitHubReviewPublishingAccessError(
                "GitHub connection not found."
            )

        review = self.review_repository.get_by_id_and_connection_id(
            review_id=review_id,
            connection_id=connection.id,
        )

        if review is None:
            raise GitHubReviewPublishingAccessError(
                "Code review not found or access denied."
            )

        if review.status != "completed":
            raise GitHubReviewPublishingValidationError(
                "Only completed code reviews can be published."
            )

        if (
            not isinstance(review.reviewed_head_sha, str)
            or not re.fullmatch(r"[0-9a-fA-F]{40}", review.reviewed_head_sha)
        ):
            raise GitHubReviewPublishingValidationError(
                "Review does not have a valid reviewed commit SHA."
            )

        return connection, review

    @staticmethod
    def _calculate_request_hash(payload: GitHubReviewRequest) -> str:
        canonical_payload = json.dumps(
            payload.model_dump(mode="json", exclude_none=True),
            sort_keys=True,
            separators=(",", ":"),
        )

        return hashlib.sha256(
            canonical_payload.encode("utf-8")
        ).hexdigest()

    def _reserve_publication(
        self,
        *,
        code_review_id: UUID,
        reviewed_head_sha: str,
        request_hash: str,
    ):
        publication = self.publication_repository.get_by_code_review_id(
            code_review_id
        )

        if publication is not None:
            self._validate_publication_state(publication)

            if publication.request_hash != request_hash:
                raise GitHubReviewPublishingValidationError(
                    "Publication payload differs from the existing reservation."
                )

            if publication.reviewed_head_sha.lower() != reviewed_head_sha.lower():
                raise GitHubReviewPublishingValidationError(
                    "Publication commit differs from the existing reservation."
                )

            return publication

        try:
            publication = self.publication_repository.create(
                code_review_id=code_review_id,
                reviewed_head_sha=reviewed_head_sha,
                request_hash=request_hash,
            )
            self.db.flush()
            return publication

        except IntegrityError as exc:
            self.db.rollback()

            # Another request may have created the reservation
            # while this request was attempting to create it.
            existing_publication = (
                self.publication_repository.get_by_code_review_id(
                    code_review_id
                )
            )

            if existing_publication is not None:
                self._validate_publication_state(existing_publication)

                if existing_publication.request_hash != request_hash:
                    raise GitHubReviewPublishingValidationError(
                        "Publication payload differs from the existing reservation."
                    ) from exc

                if (
                    existing_publication.reviewed_head_sha.lower()
                    != reviewed_head_sha.lower()
                ):
                    raise GitHubReviewPublishingValidationError(
                        "Publication commit differs from the existing reservation."
                    ) from exc

                return existing_publication

            raise GitHubReviewPublishingValidationError(
                "A publication reservation already exists or could not be confirmed. "
                "Please check its status."
            ) from exc

    def _claim_publication(self, publication) -> None:
        claimed = self.publication_repository.claim_for_publishing(
            publication.id,
            submission_started_at=datetime.now(timezone.utc),
        )

        if not claimed:
            self.db.rollback()

            raise GitHubReviewPublishingValidationError(
                "Another request has already claimed this publication. "
                "Please check its status before retrying."
            )

        self.db.commit()

    def _mark_publication_failed(self, publication) -> None:
        self.publication_repository.update(
            publication,
            status="failed",
            completed_at=datetime.now(timezone.utc),
        )

        self.db.commit()

    def _mark_publication_unknown(self, publication) -> None:
        self.publication_repository.update(
            publication,
            status="unknown",
            completed_at=datetime.now(timezone.utc),
        )

        self.db.commit()


    def _mark_publication_submitted(
        self,
        publication,
        github_response: dict,
    ) -> None:
        self.publication_repository.update(
            publication,
            status="submitted",
            github_review_id=github_response["id"],
            html_url=github_response["html_url"],
            completed_at=datetime.now(timezone.utc),
        )

        self.db.commit()

    @staticmethod
    def _validate_publication_state(publication) -> None:
        if publication.status == "pending":
            return

        if publication.status == "submitted":
            raise GitHubReviewPublishingValidationError(
                "This code review has already been published."
            )

        if publication.status == "publishing":
            raise GitHubReviewPublishingValidationError(
                "A publication attempt is already in progress. "
                "Manual reconciliation is required."
            )

        if publication.status == "unknown":
            raise GitHubReviewPublishingValidationError(
                "The previous publication outcome is unknown. "
                "Manual reconciliation is required."
            )

        if publication.status == "failed":
            raise GitHubReviewPublishingValidationError(
                "The previous publication attempt failed. "
                "A new attempt requires explicit recovery."
            )

        raise GitHubReviewPublishingValidationError(
            "Invalid publication status."
        )

    async def _get_verified_pull_request_diff(
        self,
        user_id: UUID,
        review,
    ) -> dict:
        """Ensure the pull request has not changed since the AI review."""

        diff = await self.diff_service.get_pull_request_diff(
            user_id=user_id,
            pull_request_id=review.pull_request_id,
        )

        if not isinstance(diff, dict):
            raise GitHubReviewPublishingValidationError(
                "Invalid pull request diff response."
            )

        head_sha = diff.get("head_sha")

        if (
            not isinstance(head_sha, str)
            or not re.fullmatch(r"[0-9a-fA-F]{40}", head_sha)
        ):
            raise GitHubReviewPublishingValidationError(
                "Pull request diff contains an invalid head commit SHA."
            )

        if head_sha.lower() != review.reviewed_head_sha.lower():
            raise GitHubReviewPublishingValidationError(
                "Pull request has changed since this review was generated. "
                "Please run a new AI review before publishing."
            )

        if not isinstance(diff.get("files"), list):
            raise GitHubReviewPublishingValidationError(
                "Pull request diff contains an invalid files collection."
            )

        return diff


    @staticmethod
    def _parse_repository_full_name(full_name: str) -> tuple[str, str]:
        """Validate and split a GitHub repository full name."""

        if not isinstance(full_name, str):
            raise GitHubReviewPublishingValidationError(
                "Invalid repository identity."
            )

        full_name = full_name.strip()

        if not re.fullmatch(
            r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?/[A-Za-z0-9._-]+",
            full_name,
        ):
            raise GitHubReviewPublishingValidationError(
                "Invalid repository identity."
            )

        owner, repo = full_name.split("/", 1)

        if repo in {".", ".."}:
            raise GitHubReviewPublishingValidationError(
                "Invalid repository identity."
            )

        return owner, repo


    def _build_github_review_payload(
        self,
        review,
        comments,
    ) -> dict:
        """Build a validated GitHub pull request review payload."""

        if (
            not isinstance(review.summary, str)
            or not review.summary.strip()
        ):
            raise GitHubReviewPublishingValidationError(
                "Completed review does not have a valid summary."
            )

        try:
            request = GitHubReviewRequest(
                commit_id=review.reviewed_head_sha,
                body=review.summary.strip(),
                event="COMMENT",
                comments=[
                    comment.model_dump(exclude_none=True)
                    for comment in comments
                ],
            )

            return request.model_dump(exclude_none=True)

        except ValidationError as exc:
            raise GitHubReviewPublishingValidationError(
                "GitHub review payload failed validation."
            ) from exc

    async def _prepare_github_review(
        self,
        user_id: UUID,
        review,
    ) -> dict:
        """Prepare a GitHub review without submitting it."""

        pull_request = review.pull_request
        repository = pull_request.repository

        if (
            not isinstance(pull_request.pr_number, int)
            or isinstance(pull_request.pr_number, bool)
            or pull_request.pr_number <= 0
        ):
            raise GitHubReviewPublishingValidationError(
                "Invalid pull request number."
            )

        owner, repo = self._parse_repository_full_name(
            repository.full_name
        )

        diff = await self._get_verified_pull_request_diff(
            user_id=user_id,
            review=review,
        )

        comments = self._build_github_review_comments(
            review=review,
            diff=diff,
        )

        payload = self._build_github_review_payload(
            review=review,
            comments=comments,
        )

        return {
            "owner": owner,
            "repo": repo,
            "pull_number": pull_request.pr_number,
            "payload": payload,
        }




    def _build_github_review_comments(
        self,
        review,
        diff: dict,
    ):
        """Convert persisted AI findings into validated GitHub comments."""

        try:
            findings = self.finding_repository.get_by_code_review_id(
                review.id
            )

            ai_review = AIReviewResponse(
                summary=review.summary,
                findings=[
                    {
                        "category": finding.category,
                        "severity": finding.severity,
                        "title": finding.title,
                        "description": finding.description,
                        "file_path": finding.file_path,
                        "start_line": finding.start_line,
                        "end_line": finding.end_line,
                    }
                    for finding in findings
                ],
            )

            processed_diff = AIDiffPreprocessor.preprocess(
                diff["files"]
            )

            if processed_diff.skipped_files:
                raise GitHubReviewPublishingValidationError(
                    "Some changed files could not be safely processed. "
                    "Review publication has been blocked."
                )

            return GitHubReviewCommentMapper.map_review(
                review=ai_review,
                processed_files=processed_diff.files,
            )

        except ValidationError as exc:
            raise GitHubReviewPublishingValidationError(
                "Persisted review findings failed validation."
            ) from exc


    async def publish_review(
        self,
        user_id: UUID,
        review_id: UUID,
    ) -> dict:
        """Publish a completed AI review to its GitHub pull request."""

        # 1. Verify ownership and review completion.
        connection, review = self._get_owned_completed_review(
            user_id=user_id,
            review_id=review_id,
        )

        # 2. Prepare and validate the current PR review.
        prepared = await self._prepare_github_review(
            user_id=user_id,
            review=review,
        )

        payload = GitHubReviewRequest.model_validate(
            prepared["payload"]
        )

        # 3. Decrypt the existing OAuth token before reserving publication.
        try:
            access_token = decrypt_github_token(
                connection.encrypted_access_token
            )
        except (ValueError, RuntimeError) as exc:
            raise GitHubReviewPublishingValidationError(
                "Unable to access the GitHub connection securely."
            ) from exc

        # 4. Reserve publication and calculate its idempotency hash.
        request_hash = self._calculate_request_hash(payload)

        publication = self._reserve_publication(
            code_review_id=review.id,
            reviewed_head_sha=review.reviewed_head_sha,
            request_hash=request_hash,
        )

        # 5. Atomically claim publication before the external request.
        self._claim_publication(publication)

        # 6. Submit the review to GitHub.
        github_service = (
            self.github_service
            if self.github_service is not None
            else GitHubOAuthService
        )

        try:
            github_response = (
                await github_service.create_pull_request_review(
                    access_token=access_token,
                    owner=prepared["owner"],
                    repo=prepared["repo"],
                    pull_number=prepared["pull_number"],
                    review=payload.model_dump(exclude_none=True),
                )
            )

        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code

            # A definitive client-side rejection means GitHub
            # did not accept the review.
            if 400 <= status_code < 500 and status_code != 408:
                self._mark_publication_failed(publication)

                raise GitHubReviewPublishingValidationError(
                    f"GitHub rejected the review request (HTTP {status_code})."
                ) from exc

            # Server errors and request timeouts can have uncertain outcomes.
            self._mark_publication_unknown(publication)

            raise GitHubReviewPublishingServiceError(
                "GitHub's response was uncertain. "
                "Manual reconciliation is required."
            ) from exc

        except Exception as exc:
            # The request may have reached GitHub even if the client
            # did not receive a valid response.
            self._mark_publication_unknown(publication)

            raise GitHubReviewPublishingServiceError(
                "Review submission outcome is unknown. "
                "Manual reconciliation is required."
            ) from exc

        # 7. Persist GitHub's confirmed response.
        self._mark_publication_submitted(
            publication=publication,
            github_response=github_response,
        )

        return {
            "publication_id": str(publication.id),
            "status": "submitted",
            "github_review_id": github_response["id"],
            "html_url": github_response["html_url"],
        }
