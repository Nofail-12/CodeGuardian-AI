
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock

import pytest
import httpx

from app.services.github_review_publishing_service import (
    GitHubReviewPublishingService,
    GitHubReviewPublishingValidationError,
)
from app.services.github_commit_status_publishing_service import (
    GitHubCommitStatusPublishingService,
)
from app.services.github_test_report_publishing_service import (
    GitHubTestReportPublishingService,
)


@pytest.mark.anyio
async def test_review_and_commit_status_publish_consistently(
    monkeypatch,
):
    user_id = uuid4()
    review_id = uuid4()
    publication_id = uuid4()

    head_sha = "a" * 40

    # Shared finding used by both publishing services.
    finding = SimpleNamespace(
        category="bug",
        severity="high",
        title="Potential authentication bug",
        description="The new code does not validate the input.",
        file_path="app/main.py",
        start_line=4,
        end_line=5,
    )

    repository = SimpleNamespace(
        full_name="example/repository",
    )

    pull_request = SimpleNamespace(
        pr_number=12,
        repository=repository,
    )

    review = SimpleNamespace(
        id=review_id,
        pull_request_id=uuid4(),
        pull_request=pull_request,
        reviewed_head_sha=head_sha,
        summary="Authentication changes reviewed.",
        status="completed",
    )

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token",
    )

    # A real added-line diff with the same reviewed commit SHA.
    diff = {
        "head_sha": head_sha,
        "files": [
            {
                "filename": "app/main.py",
                "status": "modified",
                "additions": 2,
                "deletions": 0,
                "changes": 2,
                "patch": (
                    "@@ -3,0 +4,2 @@\n"
                    "+result = calculate()\n"
                    "+print(result)\n"
                ),
            }
        ],
    }

    # ---------------------------------------------------------
    # 1. Configure the inline review publisher.
    # ---------------------------------------------------------

    review_github = MagicMock()
    review_github.create_pull_request_review = AsyncMock(
        return_value={
            "id": 123456,
            "html_url": (
                "https://github.com/example/repository/"
                "pull/12#pullrequestreview-123456"
            ),
            "state": "COMMENTED",
        }
    )

    review_service = GitHubReviewPublishingService(
        db=MagicMock(),
        diff_service=MagicMock(),
        github_service=review_github,
    )

    review_service.diff_service.get_pull_request_diff = AsyncMock(
        return_value=diff
    )

    review_service._get_owned_completed_review = MagicMock(
        return_value=(connection, review)
    )

    review_service.finding_repository = MagicMock()
    review_service.finding_repository.get_by_code_review_id.return_value = [
        finding
    ]


    review_publication = SimpleNamespace(id=publication_id)

    review_service._reserve_publication = MagicMock(
        return_value=review_publication
    )
    review_service._claim_publication = MagicMock()
    review_service._mark_publication_submitted = MagicMock()

    monkeypatch.setattr(
        "app.services.github_review_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    # ---------------------------------------------------------
    # 2. Configure the commit status publisher.
    # ---------------------------------------------------------

    status_github = MagicMock()
    status_github.create_commit_status = AsyncMock(
        return_value={
            "id": 654321,
            "url": (
                "https://api.github.com/repos/example/repository/"
                "statuses/" + head_sha
            ),
            "state": "failure",
            "context": "codeguardian/ai-review",
        }
    )

    status_service = GitHubCommitStatusPublishingService(
        db=MagicMock(),
        github_service=status_github,
    )

    status_service._get_owned_review = MagicMock(
        return_value=(connection, review)
    )

    status_service.finding_repository = MagicMock()
    status_service.finding_repository.get_by_code_review_id.return_value = [
        finding
    ]


    status_publication = SimpleNamespace(
        id=uuid4(),
        status="pending",
    )

    status_service._reserve_publication = MagicMock(
        return_value=status_publication
    )
    status_service._claim_publication = MagicMock()
    status_service._mark_publication_submitted = MagicMock()

    monkeypatch.setattr(
        "app.services.github_commit_status_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    # ---------------------------------------------------------
    # 3. Execute both real publishing workflows.
    # ---------------------------------------------------------

    review_result = await review_service.publish_review(
        user_id=user_id,
        review_id=review_id,
    )

    status_result = await status_service.publish_status(
        user_id=user_id,
        review_id=review_id,
    )

    # ---------------------------------------------------------
    # 4. Verify both publications reference the same commit.
    # ---------------------------------------------------------

    review_request = review_github.create_pull_request_review.await_args.kwargs[
        "review"
    ]

    status_request = status_github.create_commit_status.await_args.kwargs

    assert review_request["commit_id"] == head_sha
    assert status_request["sha"] == head_sha

    # Inline review must contain the expected finding.
    assert len(review_request["comments"]) == 1

    inline_comment = review_request["comments"][0]

    assert inline_comment["path"] == "app/main.py"
    assert inline_comment["line"] == 5
    assert inline_comment["start_line"] == 4
    assert "Potential authentication bug" in inline_comment["body"]

    # High-severity findings must produce a failing status.
    assert status_request["state"] == "failure"
    assert status_request["context"] == "codeguardian/ai-review"

    # Both GitHub requests must use the same repository and PR.
    assert review_github.create_pull_request_review.await_args.kwargs[
        "owner"
    ] == "example"

    assert review_github.create_pull_request_review.await_args.kwargs[
        "repo"
    ] == "repository"

    assert review_github.create_pull_request_review.await_args.kwargs[
        "pull_number"
    ] == 12

    assert status_request["owner"] == "example"
    assert status_request["repo"] == "repository"

    # Both publication workflows must persist their success.
    review_service._mark_publication_submitted.assert_called_once()
    status_service._mark_publication_submitted.assert_called_once()

    assert review_result["status"] == "submitted"
    assert status_result["status"] == "submitted"

    # ---------------------------------------------------------
    # 5. Verify duplicate publication prevention.
    # ---------------------------------------------------------

    # Inline review: duplicate publication must be rejected.
    review_service._reserve_publication.side_effect = (
        GitHubReviewPublishingValidationError(
            "This code review has already been published."
        )
    )

    with pytest.raises(
        GitHubReviewPublishingValidationError,
        match="already been published",
    ):
        await review_service.publish_review(
            user_id=user_id,
            review_id=review_id,
        )

    # Commit status: an existing submitted publication is reused.
    submitted_status_publication = SimpleNamespace(
        id=status_publication.id,
        status="submitted",
        github_status_id=654321,
        github_status_url=(
            "https://api.github.com/repos/example/repository/statuses/654321"
        ),
    )

    status_service._reserve_publication.return_value = (
        submitted_status_publication
    )

    duplicate_status_result = await status_service.publish_status(
        user_id=user_id,
        review_id=review_id,
    )

    assert duplicate_status_result["status"] == "submitted"
    assert duplicate_status_result["github_status_id"] == 654321

    # Neither publisher should make a second GitHub request.
    assert review_github.create_pull_request_review.await_count == 1
    assert status_github.create_commit_status.await_count == 1

@pytest.mark.anyio
async def test_test_report_publication_create_reuse_and_update(
    monkeypatch,
):
    user_id = uuid4()
    test_run_id = uuid4()
    publication_id = uuid4()

    connection = SimpleNamespace(
        id=uuid4(),
        encrypted_access_token="encrypted-token",
    )

    repository = SimpleNamespace(
        full_name="example/repository",
    )

    pull_request = SimpleNamespace(
        pr_number=12,
        repository=repository,
    )

    review = SimpleNamespace(
        id=uuid4(),
        pull_request=pull_request,
    )

    test_run = SimpleNamespace(
        id=test_run_id,
        code_review_id=review.id,
        status="passed",
        report={
            "total_tests": 2,
            "passed": 2,
            "failed": 0,
            "skipped": 0,
            "errors": 0,
            "duration_seconds": 1.5,
            "tests": [],
            "timed_out": False,
            "output_truncated": False,
            "collection_errors": [],
        },
    )

    github = MagicMock()

    github.create_pull_request_comment = AsyncMock(
        return_value={
            "id": 12345,
            "html_url": (
                "https://github.com/example/repository/"
                "pull/12#issuecomment-12345"
            ),
        }
    )

    github.update_pull_request_comment = AsyncMock(
        return_value={
            "id": 12345,
            "html_url": (
                "https://github.com/example/repository/"
                "pull/12#issuecomment-12345"
            ),
        }
    )

    service = GitHubTestReportPublishingService(
        db=MagicMock(),
        github_service=github,
    )

    service.connection_repository = MagicMock()
    service.review_repository = MagicMock()
    service.test_run_repository = MagicMock()
    service.publication_repository = MagicMock()

    service.connection_repository.get_by_user_id.return_value = (
        connection
    )
    service.test_run_repository.get_by_id.return_value = test_run
    service.review_repository.get_by_id_and_connection_id.return_value = (
        review
    )

    publication = SimpleNamespace(
        id=publication_id,
        status="pending",
        request_hash=None,
        github_comment_id=None,
        html_url=None,
    )

    # Simulate persistent publication lookup across three calls.
    service.publication_repository.get_by_test_run_id.side_effect = [
        None,
        publication,
        publication,
    ]

    def create_publication(**kwargs):
        publication.request_hash = kwargs["request_hash"]
        return publication

    service.publication_repository.create.side_effect = (
        create_publication
    )

    service.publication_repository.claim_for_publishing.return_value = True
    service.publication_repository.claim_for_updating.return_value = True

    def update_publication(instance, **kwargs):
        for field, value in kwargs.items():
            setattr(instance, field, value)

    service.publication_repository.update.side_effect = (
        update_publication
    )

    def claim_update(publication_id, **kwargs):
        assert publication_id == publication.id
        publication.request_hash = kwargs["request_hash"]
        return True

    service.publication_repository.claim_for_updating.side_effect = (
        claim_update
    )

    monkeypatch.setattr(
        "app.services.github_test_report_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    # ---------------------------------------------------------
    # 1. First publication creates a GitHub comment.
    # ---------------------------------------------------------

    first_result = await service.publish_test_report(
        user_id=user_id,
        test_run_id=test_run_id,
    )

    assert first_result["status"] == "submitted"
    assert first_result["github_comment_id"] == 12345

    github.create_pull_request_comment.assert_awaited_once()
    github.update_pull_request_comment.assert_not_awaited()

    assert publication.status == "submitted"
    assert publication.github_comment_id == 12345

    # ---------------------------------------------------------
    # 2. Repeating the same report reuses the existing comment.
    # ---------------------------------------------------------

    duplicate_result = await service.publish_test_report(
        user_id=user_id,
        test_run_id=test_run_id,
    )

    assert duplicate_result["status"] == "submitted"
    assert duplicate_result["github_comment_id"] == 12345

    github.create_pull_request_comment.assert_awaited_once()
    github.update_pull_request_comment.assert_not_awaited()

    # ---------------------------------------------------------
    # 3. A changed report updates the existing GitHub comment.
    # ---------------------------------------------------------

    test_run.report["duration_seconds"] = 2.5

    updated_result = await service.publish_test_report(
        user_id=user_id,
        test_run_id=test_run_id,
    )

    assert updated_result["status"] == "submitted"
    assert updated_result["github_comment_id"] == 12345

    github.create_pull_request_comment.assert_awaited_once()
    github.update_pull_request_comment.assert_awaited_once()

    update_request = (
        github.update_pull_request_comment.await_args.kwargs
    )

    assert update_request["comment_id"] == 12345
    assert update_request["owner"] == "example"
    assert update_request["repo"] == "repository"
    assert "Test Execution Report" in update_request["body"]

    assert publication.status == "submitted"
    assert publication.github_comment_id == 12345

@pytest.mark.anyio
async def test_test_report_unknown_outcome_prevents_duplicate_retry(
    monkeypatch,
):
    user_id = uuid4()
    test_run_id = uuid4()

    connection = SimpleNamespace(
        id=uuid4(),
        encrypted_access_token="encrypted-token",
    )

    repository = SimpleNamespace(
        full_name="example/repository",
    )

    pull_request = SimpleNamespace(
        pr_number=12,
        repository=repository,
    )

    review = SimpleNamespace(
        id=uuid4(),
        pull_request=pull_request,
    )

    test_run = SimpleNamespace(
        id=test_run_id,
        code_review_id=review.id,
        status="passed",
        report={
            "total_tests": 2,
            "passed": 2,
            "failed": 0,
            "skipped": 0,
            "errors": 0,
            "duration_seconds": 1.5,
            "tests": [],
            "timed_out": False,
            "output_truncated": False,
            "collection_errors": [],
        },
    )

    publication = SimpleNamespace(
        id=uuid4(),
        status="pending",
        request_hash=None,
        github_comment_id=None,
        html_url=None,
    )

    github = MagicMock()

    response = httpx.Response(
        500,
        request=httpx.Request(
            "POST",
            "https://api.github.com/repos/example/repository/issues/12/comments",
        ),
    )

    github.create_pull_request_comment = AsyncMock(
        side_effect=httpx.HTTPStatusError(
            "Internal Server Error",
            request=response.request,
            response=response,
        )
    )

    service = GitHubTestReportPublishingService(
        db=MagicMock(),
        github_service=github,
    )

    service.connection_repository = MagicMock()
    service.review_repository = MagicMock()
    service.test_run_repository = MagicMock()
    service.publication_repository = MagicMock()

    service.connection_repository.get_by_user_id.return_value = connection
    service.test_run_repository.get_by_id.return_value = test_run
    service.review_repository.get_by_id_and_connection_id.return_value = review

    service.publication_repository.get_by_test_run_id.side_effect = [
        None,
        publication,
    ]

    service.publication_repository.create.return_value = publication
    service.publication_repository.claim_for_publishing.return_value = True

    def update_publication(instance, **kwargs):
        for field, value in kwargs.items():
            setattr(instance, field, value)

    service.publication_repository.update.side_effect = update_publication

    monkeypatch.setattr(
        "app.services.github_test_report_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    # First attempt: GitHub returns HTTP 500.
    from app.services.github_test_report_publishing_service import (
        GitHubTestReportPublishingServiceError,
        GitHubTestReportPublishingValidationError,
    )

    with pytest.raises(GitHubTestReportPublishingServiceError):
        await service.publish_test_report(
            user_id=user_id,
            test_run_id=test_run_id,
        )

    assert publication.status == "unknown"
    github.create_pull_request_comment.assert_awaited_once()

    # Second attempt: unknown outcome must require manual reconciliation.
    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match="outcome is unknown",
    ):
        await service.publish_test_report(
            user_id=user_id,
            test_run_id=test_run_id,
        )

    # No duplicate GitHub request is allowed.
    github.create_pull_request_comment.assert_awaited_once()