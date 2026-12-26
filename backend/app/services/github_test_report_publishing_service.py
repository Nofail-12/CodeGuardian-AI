
import hashlib
import json
from datetime import datetime, timezone
from uuid import UUID

import httpx
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.github_token_encryption import decrypt_github_token
from app.repositories.code_review_repository import CodeReviewRepository
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)
from app.repositories.github_test_report_publication_repository import (
    GitHubTestReportPublicationRepository,
)
from app.repositories.test_run_repository import TestRunRepository
from app.schemas.test_execution_report import TestExecutionReport
from app.services.github_oauth_service import GitHubOAuthService
from app.services.github_test_report_formatter import (
    GitHubTestReportFormatter,
)


class GitHubTestReportPublishingError(Exception):
    """Base exception for test report publication failures."""


class GitHubTestReportPublishingAccessError(
    GitHubTestReportPublishingError
):
    """Raised when a user cannot access a test run."""


class GitHubTestReportPublishingValidationError(
    GitHubTestReportPublishingError
):
    """Raised when a test report cannot safely be published."""

class GitHubTestReportPublishingServiceError(
    GitHubTestReportPublishingError
):
    """Raised when GitHub publication has an uncertain outcome."""

class GitHubTestReportPublishingService:
    """Publish structured test execution reports to GitHub."""

    COMPLETED_STATUSES = {"passed", "failed", "error"}

    def __init__(
        self,
        db: Session,
        *,
        github_service=None,
    ):
        self.db = db
        self.github_service = (
            github_service or GitHubOAuthService()
        )

        self.connection_repository = (
            GitHubOAuthConnectionRepository(db)
        )
        self.review_repository = CodeReviewRepository(db)
        self.test_run_repository = TestRunRepository(db)
        self.publication_repository = (
            GitHubTestReportPublicationRepository(db)
        )

    def _get_owned_completed_test_run(
        self,
        user_id: UUID,
        test_run_id: UUID,
    ):
        connection = self.connection_repository.get_by_user_id(
            user_id
        )

        if connection is None:
            raise GitHubTestReportPublishingAccessError(
                "GitHub connection not found."
            )

        test_run = self.test_run_repository.get_by_id(
            test_run_id
        )

        if test_run is None:
            raise GitHubTestReportPublishingAccessError(
                "Test run not found or access denied."
            )

        review = self.review_repository.get_by_id_and_connection_id(
            review_id=test_run.code_review_id,
            connection_id=connection.id,
        )

        if review is None:
            raise GitHubTestReportPublishingAccessError(
                "Test run not found or access denied."
            )

        if test_run.status not in self.COMPLETED_STATUSES:
            raise GitHubTestReportPublishingValidationError(
                "Only completed test runs can be published."
            )

        if not isinstance(test_run.report, dict):
            raise GitHubTestReportPublishingValidationError(
                "Test run does not contain a structured execution report."
            )

        try:
            report = TestExecutionReport.model_validate(
                test_run.report
            )
        except ValidationError as exc:
            raise GitHubTestReportPublishingValidationError(
                "Stored test execution report is invalid."
            ) from exc

        return connection, review, test_run, report

    
    def _prepare_publication_payload(
        self,
        review,
        test_run,
        report: TestExecutionReport,
    ) -> dict:
        pull_request = review.pull_request

        if pull_request is None or pull_request.repository is None:
            raise GitHubTestReportPublishingValidationError(
                "Pull request repository information is unavailable."
            )

        full_name = pull_request.repository.full_name

        if not isinstance(full_name, str):
            raise GitHubTestReportPublishingValidationError(
                "Invalid GitHub repository name."
            )

        parts = full_name.split("/")

        if (
            len(parts) != 2
            or not all(parts)
            or any(part != part.strip() for part in parts)
        ):
            raise GitHubTestReportPublishingValidationError(
                "Invalid GitHub repository name."
            )

        owner, repo = parts
        issue_number = pull_request.pr_number

        if (
            isinstance(issue_number, bool)
            or not isinstance(issue_number, int)
            or issue_number <= 0
        ):
            raise GitHubTestReportPublishingValidationError(
                "Invalid pull request number."
            )

        body = GitHubTestReportFormatter.format_report(
            test_run_id=test_run.id,
            status=test_run.status,
            report=report,
        )

        payload = {
            "owner": owner,
            "repo": repo,
            "issue_number": issue_number,
            "body": body,
        }

        canonical_payload = json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
        )

        payload["request_hash"] = hashlib.sha256(
            canonical_payload.encode("utf-8")
        ).hexdigest()

        return payload

    
    def _reserve_publication(
        self,
        test_run_id: UUID,
        request_hash: str,
    ):
        publication = (
            self.publication_repository.get_by_test_run_id(
                test_run_id
            )
        )


        if publication is not None:
            self._validate_publication_state(publication)

            if (
                publication.status != "submitted"
                and publication.request_hash != request_hash
            ):
                raise GitHubTestReportPublishingValidationError(
                    "An existing publication has a different report. "
                    "It must be reconciled before continuing."
                )

            return publication, False


        try:
            publication = self.publication_repository.create(
                test_run_id=test_run_id,
                request_hash=request_hash,
            )
            self.db.commit()

            return publication, True

        except IntegrityError:
            self.db.rollback()

            publication = (
                self.publication_repository.get_by_test_run_id(
                    test_run_id
                )
            )

            if publication is None:
                raise
            self._validate_publication_state(publication)

            if publication.request_hash != request_hash:
                raise GitHubTestReportPublishingValidationError(
                    "An existing publication has a different report. "
                    "It must be reconciled before continuing."
                )

            return publication, False

    
    def _claim_publication_for_create(self, publication) -> None:
        claimed = self.publication_repository.claim_for_publishing(
            publication.id,
            submission_started_at=datetime.now(timezone.utc),
        )

        if not claimed:
            self.db.rollback()
            raise GitHubTestReportPublishingValidationError(
                "Publication could not be claimed. "
                "Please reconcile its current state."
            )

        self.db.commit()

    def _claim_publication_for_update(
        self,
        publication,
        request_hash: str,
    ) -> None:
        claimed = self.publication_repository.claim_for_updating(
            publication.id,
            request_hash=request_hash,
            submission_started_at=datetime.now(timezone.utc),
        )

        if not claimed:
            self.db.rollback()
            raise GitHubTestReportPublishingValidationError(
                "Publication could not be claimed for updating. "
                "Please reconcile its current state."
            )

        self.db.commit()

    
    def _mark_publication_submitted(
        self,
        publication,
        *,
        github_comment_id: int,
        html_url: str,
    ) -> None:
        self.publication_repository.update(
            publication,
            status="submitted",
            github_comment_id=github_comment_id,
            html_url=html_url,
            completed_at=datetime.now(timezone.utc),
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

    
    
    async def publish_test_report(
        self,
        user_id: UUID,
        test_run_id: UUID,
    ) -> dict:
        connection, review, test_run, report = (
            self._get_owned_completed_test_run(
                user_id=user_id,
                test_run_id=test_run_id,
            )
        )

        payload = self._prepare_publication_payload(
            review=review,
            test_run=test_run,
            report=report,
        )

        try:
            access_token = decrypt_github_token(
                connection.encrypted_access_token
            )
        except (ValueError, RuntimeError) as exc:
            raise GitHubTestReportPublishingValidationError(
                "Unable to access the GitHub connection securely."
            ) from exc

        publication, _ = self._reserve_publication(
            test_run_id=test_run.id,
            request_hash=payload["request_hash"],
        )

        is_update = publication.status == "submitted"

        if is_update:
            if publication.request_hash == payload["request_hash"]:
                return {
                    "publication_id": str(publication.id),
                    "status": "submitted",
                    "github_comment_id": publication.github_comment_id,
                    "html_url": publication.html_url,
                }

            self._claim_publication_for_update(
                publication,
                request_hash=payload["request_hash"],
            )

        else:
            self._claim_publication_for_create(publication)

        try:
            if is_update:
                github_response = (
                    await self.github_service.update_pull_request_comment(
                        access_token=access_token,
                        owner=payload["owner"],
                        repo=payload["repo"],
                        comment_id=publication.github_comment_id,
                        body=payload["body"],
                    )
                )
            else:
                github_response = (
                    await self.github_service.create_pull_request_comment(
                        access_token=access_token,
                        owner=payload["owner"],
                        repo=payload["repo"],
                        issue_number=payload["issue_number"],
                        body=payload["body"],
                    )
                )

        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code

            if 400 <= status_code < 500 and status_code != 408:
                self._mark_publication_failed(publication)

                raise GitHubTestReportPublishingValidationError(
                    f"GitHub rejected the test report (HTTP {status_code})."
                ) from exc

            self._mark_publication_unknown(publication)

            raise GitHubTestReportPublishingServiceError(
                "GitHub's response was uncertain. "
                "Manual reconciliation is required."
            ) from exc

        except Exception as exc:
            self._mark_publication_unknown(publication)

            raise GitHubTestReportPublishingServiceError(
                "Test report publication outcome is unknown. "
                "Manual reconciliation is required."
            ) from exc

        self._mark_publication_submitted(
            publication,
            github_comment_id=github_response["id"],
            html_url=github_response["html_url"],
        )

        return {
            "publication_id": str(publication.id),
            "status": "submitted",
            "github_comment_id": github_response["id"],
            "html_url": github_response["html_url"],
        }

    
    @staticmethod
    def _validate_publication_state(publication) -> None:
        if publication.status == "pending":
            return

        if publication.status == "submitted":
            if publication.github_comment_id is None:
                raise GitHubTestReportPublishingValidationError(
                    "Submitted publication has no GitHub comment ID. "
                    "Manual reconciliation is required."
                )
            return

        if publication.status == "publishing":
            raise GitHubTestReportPublishingValidationError(
                "A publication attempt is already in progress. "
                "Manual reconciliation is required."
            )

        if publication.status == "unknown":
            raise GitHubTestReportPublishingValidationError(
                "The previous publication outcome is unknown. "
                "Manual reconciliation is required."
            )

        if publication.status == "failed":
            raise GitHubTestReportPublishingValidationError(
                "The previous publication attempt failed. "
                "Explicit recovery is required."
            )

        raise GitHubTestReportPublishingValidationError(
            "Invalid publication status."
        )



