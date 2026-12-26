
from sqlalchemy.orm import Session

import re
import hashlib
import json
from sqlalchemy.exc import IntegrityError
from datetime import datetime, timezone

import httpx

from app.core.github_token_encryption import decrypt_github_token
from app.services.github_oauth_service import GitHubOAuthService

from app.repositories.code_review_repository import (
    CodeReviewRepository,
)
from app.repositories.review_finding_repository import (
    ReviewFindingRepository,
)
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)
from app.repositories.github_commit_status_publication_repository import (
    GitHubCommitStatusPublicationRepository,
)


class GitHubCommitStatusPublishingError(Exception):
    """Base exception for commit status publishing failures."""


class GitHubCommitStatusPublishingAccessError(
    GitHubCommitStatusPublishingError
):
    """Raised when a user cannot access the requested review."""

class GitHubCommitStatusPublishingServiceError(
    GitHubCommitStatusPublishingError
):
    """Raised when the GitHub publication outcome is uncertain."""

class GitHubCommitStatusPublishingValidationError(
    GitHubCommitStatusPublishingError
):
    """Raised when a commit status cannot safely be published."""


class GitHubCommitStatusPublishingService:
    """Publish AI review outcomes as GitHub commit statuses."""

    CONTEXT = "codeguardian/ai-review"

    def __init__(self, db: Session, *, github_service=None):
        self.db = db
        self.github_service = github_service or GitHubOAuthService()

        self.review_repository = CodeReviewRepository(db)
        self.finding_repository = ReviewFindingRepository(db)
        self.connection_repository = (
            GitHubOAuthConnectionRepository(db)
        )
        self.publication_repository = (
            GitHubCommitStatusPublicationRepository(db)
        )

    
    def _get_owned_review(
        self,
        user_id,
        review_id,
    ):
        """Retrieve a review belonging to the user's GitHub connection."""

        connection = self.connection_repository.get_by_user_id(
            user_id
        )

        if connection is None:
            raise GitHubCommitStatusPublishingAccessError(
                "GitHub connection not found."
            )

        review = self.review_repository.get_by_id_and_connection_id(
            review_id=review_id,
            connection_id=connection.id,
        )

        if review is None:
            raise GitHubCommitStatusPublishingAccessError(
                "Code review not found or access denied."
            )

        return connection, review

    
    @staticmethod
    def _validate_reviewed_head_sha(review) -> str:
        """Validate the exact commit SHA analyzed by CodeGuardian."""

        sha = review.reviewed_head_sha

        if (
            not isinstance(sha, str)
            or not re.fullmatch(r"[0-9a-fA-F]{40}", sha)
        ):
            raise GitHubCommitStatusPublishingValidationError(
                "Review does not have a valid reviewed commit SHA."
            )

        return sha.lower()

    
    @staticmethod
    def _validate_review_status(review) -> None:
        """Ensure the review is in a publishable lifecycle state."""

        allowed_statuses = {
            "in_progress",
            "completed",
            "failed",
        }

        if review.status not in allowed_statuses:
            raise GitHubCommitStatusPublishingValidationError(
                f"Unsupported code review status: {review.status}"
            )

    
    def _prepare_status_payload(self, review) -> dict:
        """Build the validated GitHub commit status payload."""

        self._validate_review_status(review)

        sha = self._validate_reviewed_head_sha(review)

        findings = []

        if review.status == "completed":
            findings = self.finding_repository.get_by_code_review_id(
                review.id
            )

        state, description = self._determine_status(
            review,
            findings,
        )

        return {
            "sha": sha,
            "state": state,
            "description": description,
            "context": self.CONTEXT,
        }

    
    @staticmethod
    def _calculate_request_hash(payload: dict) -> str:
        """Calculate a deterministic hash for a commit status request."""

        canonical_payload = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
        )

        return hashlib.sha256(
            canonical_payload.encode("utf-8")
        ).hexdigest()

    
    def _reserve_publication(
        self,
        *,
        code_review_id,
        reviewed_head_sha: str,
        payload: dict,
        request_hash: str,
    ):
        """Reserve a unique commit status publication."""

        publication = self.publication_repository.get_by_request(
            code_review_id=code_review_id,
            reviewed_head_sha=reviewed_head_sha,
            context=payload["context"],
            published_state=payload["state"],
            request_hash=request_hash,
        )

        if publication is not None:
            return publication

        try:
            publication = self.publication_repository.create(
                code_review_id=code_review_id,
                reviewed_head_sha=reviewed_head_sha,
                context=payload["context"],
                published_state=payload["state"],
                description=payload["description"],
                target_url=None,
                request_hash=request_hash,
            )

            self.db.flush()

            return publication

        except IntegrityError as exc:
            self.db.rollback()

            # Another request may have created the same reservation.
            existing_publication = (
                self.publication_repository.get_by_request(
                    code_review_id=code_review_id,
                    reviewed_head_sha=reviewed_head_sha,
                    context=payload["context"],
                    published_state=payload["state"],
                    request_hash=request_hash,
                )
            )

            if existing_publication is not None:
                return existing_publication

            raise GitHubCommitStatusPublishingValidationError(
                "Publication reservation already exists or "
                "could not be confirmed."
            ) from exc

    
    def _validate_publication_state(self, publication):
        """Prevent unsafe retries of existing publication attempts."""

        if publication.status == "pending":
            return

        if publication.status == "submitted":
            return

        if publication.status in {"publishing", "unknown"}:
            raise GitHubCommitStatusPublishingValidationError(
                "Publication outcome is uncertain. Manual reconciliation "
                "is required before another attempt."
            )

        if publication.status == "failed":
            raise GitHubCommitStatusPublishingValidationError(
                "Previous publication failed. Manual recovery is required."
            )

        raise GitHubCommitStatusPublishingValidationError(
            "Publication has an unsupported status."
        )
    
    def _claim_publication(self, publication):
        """Atomically claim a pending publication before GitHub submission."""

        claimed = self.publication_repository.claim_for_publishing(
            publication_id=publication.id,
            submission_started_at=datetime.now(timezone.utc),
        )

        if not claimed:
            self.db.rollback()

            raise GitHubCommitStatusPublishingValidationError(
                "Publication could not be claimed. Another request may "
                "already be processing it."
            )

        self.db.commit()
    
    def _mark_publication_submitted(
        self,
        publication,
        *,
        github_status_id: int,
        github_status_url: str,
    ):
        """Persist a successfully published GitHub commit status."""

        self.publication_repository.update(
            publication,
            status="submitted",
            github_status_id=github_status_id,
            github_status_url=github_status_url,
            completed_at=datetime.now(timezone.utc),
        )

        self.db.commit()

    def _mark_publication_failed(self, publication):
        """Persist a definitive GitHub publication failure."""

        self.publication_repository.update(
            publication,
            status="failed",
            completed_at=datetime.now(timezone.utc),
        )

        self.db.commit()

    def _mark_publication_unknown(self, publication):
        """Persist an uncertain GitHub publication outcome."""

        self.publication_repository.update(
            publication,
            status="unknown",
            completed_at=datetime.now(timezone.utc),
        )

        self.db.commit()

    
    async def publish_status(
        self,
        user_id,
        review_id,
    ) -> dict:
        """Publish an AI review outcome as a GitHub commit status."""

        connection, review = self._get_owned_review(
            user_id=user_id,
            review_id=review_id,
        )

        payload = self._prepare_status_payload(review)

        # Resolve the repository and pull request information.
        pull_request = review.pull_request
        repository = pull_request.repository

        full_name = repository.full_name

        if not isinstance(full_name, str):
            raise GitHubCommitStatusPublishingValidationError(
                "Repository full name is invalid."
            )

        parts = full_name.split("/")

        if (
            len(parts) != 2
            or not all(
                re.fullmatch(r"[A-Za-z0-9_.-]+", part)
                for part in parts
            )
        ):
            raise GitHubCommitStatusPublishingValidationError(
                "Repository full name must use owner/repository format."
            )

        owner, repo = parts

        try:
            access_token = decrypt_github_token(
                connection.encrypted_access_token
            )
        except (ValueError, RuntimeError) as exc:
            raise GitHubCommitStatusPublishingValidationError(
                "Unable to access the GitHub connection securely."
            ) from exc

        request_hash = self._calculate_request_hash(payload)

        publication = self._reserve_publication(
            code_review_id=review.id,
            reviewed_head_sha=payload["sha"],
            payload=payload,
            request_hash=request_hash,
        )

        self._validate_publication_state(publication)

        if publication.status == "submitted":
            return {
                "publication_id": str(publication.id),
                "status": "submitted",
                "github_status_id": publication.github_status_id,
                "github_status_url": publication.github_status_url,
            }

        self._claim_publication(publication)

        try:
            github_response = (
                await self.github_service.create_commit_status(
                    access_token=access_token,
                    owner=owner,
                    repo=repo,
                    sha=payload["sha"],
                    state=payload["state"],
                    description=payload["description"],
                    context=payload["context"],
                )
            )

        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code

            if 400 <= status_code < 500 and status_code != 408:
                self._mark_publication_failed(publication)

                raise GitHubCommitStatusPublishingValidationError(
                    f"GitHub rejected the commit status (HTTP {status_code})."
                ) from exc

            self._mark_publication_unknown(publication)

            raise GitHubCommitStatusPublishingServiceError(
                "GitHub's response was uncertain. "
                "Manual reconciliation is required."
            ) from exc

        except Exception as exc:
            self._mark_publication_unknown(publication)

            raise GitHubCommitStatusPublishingServiceError(
                "Commit status publication outcome is unknown. "
                "Manual reconciliation is required."
            ) from exc

        self._mark_publication_submitted(
            publication,
            github_status_id=github_response["id"],
            github_status_url=github_response["url"],
        )

        return {
            "publication_id": str(publication.id),
            "status": "submitted",
            "github_status_id": github_response["id"],
            "github_status_url": github_response["url"],
        }



    @staticmethod
    def _determine_status(review, findings) -> tuple[str, str]:
        """Map a CodeGuardian review outcome to a GitHub status."""

        if review.status == "in_progress":
            return (
                "pending",
                "AI code review is in progress.",
            )

        if review.status == "failed":
            return (
                "error",
                "AI code review could not be completed.",
            )

        if review.status == "completed":
            has_serious_findings = any(
                finding.severity in {"critical", "high"}
                for finding in findings
            )

            if has_serious_findings:
                return (
                    "failure",
                    "AI review found high or critical severity issues.",
                )

            return (
                "success",
                "AI code review completed without high or critical issues.",
            )

        raise GitHubCommitStatusPublishingValidationError(
            f"Unsupported code review status: {review.status}"
        )
