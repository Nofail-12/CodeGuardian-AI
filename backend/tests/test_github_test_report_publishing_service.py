
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from sqlalchemy.exc import IntegrityError

from app.services.github_test_report_publishing_service import (
    GitHubTestReportPublishingService,
    GitHubTestReportPublishingAccessError,
    GitHubTestReportPublishingValidationError,
    GitHubTestReportPublishingServiceError,
)



@pytest.fixture
def service():
    db = MagicMock()

    instance = GitHubTestReportPublishingService(
        db,
        github_service=MagicMock(),
    )

    instance.connection_repository = MagicMock()
    instance.review_repository = MagicMock()
    instance.test_run_repository = MagicMock()
    instance.publication_repository = MagicMock()

    return instance


@pytest.fixture
def owned_test_run(service):
    connection = MagicMock()
    connection.id = uuid4()

    review = MagicMock()
    review.id = uuid4()

    test_run = MagicMock()
    test_run.id = uuid4()
    test_run.code_review_id = review.id
    test_run.status = "passed"
    test_run.report = {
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
    }

    service.connection_repository.get_by_user_id.return_value = (
        connection
    )
    service.test_run_repository.get_by_id.return_value = test_run
    service.review_repository.get_by_id_and_connection_id.return_value = (
        review
    )

    return connection, review, test_run


def test_get_owned_completed_test_run_succeeds(
    service,
    owned_test_run,
):
    connection, review, test_run = owned_test_run
    user_id = uuid4()

    result = service._get_owned_completed_test_run(
        user_id,
        test_run.id,
    )

    assert result[0] is connection
    assert result[1] is review
    assert result[2] is test_run
    assert result[3].total_tests == 2

    service.review_repository.get_by_id_and_connection_id.assert_called_once_with(
        review_id=test_run.code_review_id,
        connection_id=connection.id,
    )


def test_get_owned_completed_test_run_rejects_missing_connection(
    service,
):
    service.connection_repository.get_by_user_id.return_value = None

    with pytest.raises(
        GitHubTestReportPublishingAccessError,
        match="GitHub connection not found",
    ):
        service._get_owned_completed_test_run(
            uuid4(),
            uuid4(),
        )


def test_get_owned_completed_test_run_rejects_missing_test_run(
    service,
    owned_test_run,
):
    connection, _, _ = owned_test_run
    service.test_run_repository.get_by_id.return_value = None

    with pytest.raises(
        GitHubTestReportPublishingAccessError,
        match="Test run not found",
    ):
        service._get_owned_completed_test_run(
            uuid4(),
            uuid4(),
        )


def test_get_owned_completed_test_run_rejects_unauthorized_review(
    service,
    owned_test_run,
):
    _, _, test_run = owned_test_run

    service.review_repository.get_by_id_and_connection_id.return_value = (
        None
    )

    with pytest.raises(
        GitHubTestReportPublishingAccessError,
        match="Test run not found or access denied",
    ):
        service._get_owned_completed_test_run(
            uuid4(),
            test_run.id,
        )


@pytest.mark.parametrize("status", ["pending", "running"])
def test_get_owned_completed_test_run_rejects_incomplete_execution(
    service,
    owned_test_run,
    status,
):
    _, _, test_run = owned_test_run
    test_run.status = status

    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match="Only completed test runs",
    ):
        service._get_owned_completed_test_run(
            uuid4(),
            test_run.id,
        )


def test_get_owned_completed_test_run_rejects_missing_report(
    service,
    owned_test_run,
):
    _, _, test_run = owned_test_run
    test_run.report = None

    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match="does not contain a structured execution report",
    ):
        service._get_owned_completed_test_run(
            uuid4(),
            test_run.id,
        )


def test_get_owned_completed_test_run_rejects_invalid_report(
    service,
    owned_test_run,
):
    _, _, test_run = owned_test_run
    test_run.report = {"total_tests": -1}

    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match="Stored test execution report is invalid",
    ):
        service._get_owned_completed_test_run(
            uuid4(),
            test_run.id,
        )


def test_prepare_publication_payload_succeeds(
    service,
    owned_test_run,
):
    _, review, test_run = owned_test_run

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42

    review.pull_request = pull_request

    _, _, _, report = service._get_owned_completed_test_run(
        uuid4(),
        test_run.id,
    )

    payload = service._prepare_publication_payload(
        review,
        test_run,
        report,
    )

    assert payload["owner"] == "octocat"
    assert payload["repo"] == "hello-world"
    assert payload["issue_number"] == 42
    assert "CodeGuardian" in payload["body"]
    assert len(payload["request_hash"]) == 64


def test_prepare_publication_payload_generates_stable_hash(
    service,
    owned_test_run,
):
    _, review, test_run = owned_test_run

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42

    review.pull_request = pull_request

    _, _, _, report = service._get_owned_completed_test_run(
        uuid4(),
        test_run.id,
    )

    first = service._prepare_publication_payload(
        review,
        test_run,
        report,
    )
    second = service._prepare_publication_payload(
        review,
        test_run,
        report,
    )

    assert first["request_hash"] == second["request_hash"]


@pytest.mark.parametrize(
    "full_name",
    ["", "octocat", "octocat/hello/world", "/hello-world", "octocat/"],
)
def test_prepare_publication_payload_rejects_invalid_repository_name(
    service,
    owned_test_run,
    full_name,
):
    _, review, test_run = owned_test_run

    repository = MagicMock()
    repository.full_name = full_name

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42

    review.pull_request = pull_request

    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match="Invalid GitHub repository name",
    ):
        service._prepare_publication_payload(
            review,
            test_run,
            None,
        )


@pytest.mark.parametrize("issue_number", [0, -1, True, "42", None])
def test_prepare_publication_payload_rejects_invalid_pr_number(
    service,
    owned_test_run,
    issue_number,
):
    _, review, test_run = owned_test_run

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = issue_number

    review.pull_request = pull_request

    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match="Invalid pull request number",
    ):
        service._prepare_publication_payload(
            review,
            test_run,
            None,
        )


def test_prepare_publication_payload_rejects_missing_pull_request(
    service,
    owned_test_run,
):
    _, review, test_run = owned_test_run
    review.pull_request = None

    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match="Pull request repository information is unavailable",
    ):
        service._prepare_publication_payload(
            review,
            test_run,
            None,
        )


def test_prepare_publication_payload_rejects_missing_repository(
    service,
    owned_test_run,
):
    _, review, test_run = owned_test_run

    pull_request = MagicMock()
    pull_request.repository = None

    review.pull_request = pull_request

    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match="Pull request repository information is unavailable",
    ):
        service._prepare_publication_payload(
            review,
            test_run,
            None,
        )


def test_reserve_publication_creates_new_record(service):
    test_run_id = uuid4()
    request_hash = "a" * 64

    publication = MagicMock()
    publication.request_hash = request_hash

    service.publication_repository.get_by_test_run_id.return_value = None
    service.publication_repository.create.return_value = publication

    result, created = service._reserve_publication(
        test_run_id,
        request_hash,
    )

    assert result is publication
    assert created is True

    service.publication_repository.create.assert_called_once_with(
        test_run_id=test_run_id,
        request_hash=request_hash,
    )
    service.db.commit.assert_called_once()


def test_reserve_publication_reuses_existing_record(service):
    test_run_id = uuid4()
    request_hash = "a" * 64

    publication = MagicMock()
    publication.status = "pending"
    publication.request_hash = request_hash

    service.publication_repository.get_by_test_run_id.return_value = (
        publication
    )

    result, created = service._reserve_publication(
        test_run_id,
        request_hash,
    )

    assert result is publication
    assert created is False

    service.publication_repository.create.assert_not_called()
    service.db.commit.assert_not_called()


def test_reserve_publication_rejects_different_request_hash(service):
    publication = MagicMock()
    publication.status = "pending"
    publication.request_hash = "b" * 64

    service.publication_repository.get_by_test_run_id.return_value = (
        publication
    )

    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match="different report",
    ):
        service._reserve_publication(
            uuid4(),
            "a" * 64,
        )

    service.publication_repository.create.assert_not_called()


def test_reserve_publication_handles_concurrent_creation(service):
    test_run_id = uuid4()
    request_hash = "a" * 64

    publication = MagicMock()
    publication.status = "pending"
    publication.request_hash = request_hash

    service.publication_repository.get_by_test_run_id.side_effect = [
        None,
        publication,
    ]
    service.publication_repository.create.side_effect = IntegrityError(
        "INSERT",
        {},
        Exception("duplicate"),
    )

    result, created = service._reserve_publication(
        test_run_id,
        request_hash,
    )

    assert result is publication
    assert created is False
    service.db.rollback.assert_called_once()
    assert service.publication_repository.get_by_test_run_id.call_count == 2


def test_reserve_publication_propagates_unresolved_integrity_error(
    service,
):
    service.publication_repository.get_by_test_run_id.side_effect = [
        None,
        None,
    ]
    service.publication_repository.create.side_effect = IntegrityError(
        "INSERT",
        {},
        Exception("database constraint"),
    )

    with pytest.raises(IntegrityError):
        service._reserve_publication(
            uuid4(),
            "a" * 64,
        )

    service.db.rollback.assert_called_once()


def test_reserve_publication_rejects_concurrent_different_hash(service):
    publication = MagicMock()
    publication.status = "pending"
    publication.request_hash = "b" * 64

    service.publication_repository.get_by_test_run_id.side_effect = [
        None,
        publication,
    ]
    service.publication_repository.create.side_effect = IntegrityError(
        "INSERT",
        {},
        Exception("duplicate"),
    )

    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match="different report",
    ):
        service._reserve_publication(
            uuid4(),
            "a" * 64,
        )

    service.db.rollback.assert_called_once()


@pytest.mark.parametrize(
    "status",
    ["pending", "submitted"],
)
def test_validate_publication_state_accepts_valid_states(status):
    publication = MagicMock()
    publication.status = status
    publication.github_comment_id = 12345

    GitHubTestReportPublishingService._validate_publication_state(
        publication
    )


def test_validate_publication_state_rejects_submitted_without_comment_id():
    publication = MagicMock()
    publication.status = "submitted"
    publication.github_comment_id = None

    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match="no GitHub comment ID",
    ):
        GitHubTestReportPublishingService._validate_publication_state(
            publication
        )


@pytest.mark.parametrize(
    ("status", "expected_message"),
    [
        ("publishing", "already in progress"),
        ("unknown", "outcome is unknown"),
        ("failed", "Explicit recovery is required"),
        ("invalid", "Invalid publication status"),
    ],
)
def test_validate_publication_state_rejects_unsafe_states(
    status,
    expected_message,
):
    publication = MagicMock()
    publication.status = status
    publication.github_comment_id = None

    with pytest.raises(
        GitHubTestReportPublishingValidationError,
        match=expected_message,
    ):
        GitHubTestReportPublishingService._validate_publication_state(
            publication
        )


@pytest.mark.anyio
async def test_publish_test_report_creates_github_comment(
    service,
    owned_test_run,
):
    connection, review, test_run = owned_test_run

    connection.encrypted_access_token = "encrypted-token"

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42

    review.pull_request = pull_request

    publication = MagicMock()
    publication.id = uuid4()
    publication.status = "pending"
    publication.request_hash = "a" * 64
    publication.github_comment_id = None

    service.publication_repository.get_by_test_run_id.return_value = None
    service.publication_repository.create.return_value = publication
    service.publication_repository.claim_for_publishing.return_value = True

    service.github_service.create_pull_request_comment = AsyncMock(
        return_value={
            "id": 12345,
            "html_url": "https://github.com/octocat/hello-world/pull/42#issuecomment-12345",
        }
    )

    with patch(
        "app.services.github_test_report_publishing_service.decrypt_github_token",
        return_value="decrypted-token",
    ):
        result = await service.publish_test_report(
            user_id=uuid4(),
            test_run_id=test_run.id,
        )

    assert result == {
        "publication_id": str(publication.id),
        "status": "submitted",
        "github_comment_id": 12345,
        "html_url": "https://github.com/octocat/hello-world/pull/42#issuecomment-12345",
    }

    service.github_service.create_pull_request_comment.assert_awaited_once()

    service.github_service.update_pull_request_comment.assert_not_called()

    service.publication_repository.claim_for_publishing.assert_called_once()

    update_call = service.publication_repository.update.call_args

    assert update_call.args[0] is publication
    assert update_call.kwargs["status"] == "submitted"
    assert update_call.kwargs["github_comment_id"] == 12345
    assert update_call.kwargs["html_url"].endswith("issuecomment-12345")
    assert update_call.kwargs["completed_at"] is not None

    assert service.db.commit.call_count == 3


@pytest.mark.anyio
async def test_publish_test_report_reuses_existing_submitted_comment(
    service,
    owned_test_run,
):
    connection, review, test_run = owned_test_run

    connection.encrypted_access_token = "encrypted-token"

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42

    review.pull_request = pull_request

    existing_publication = MagicMock()
    existing_publication.id = uuid4()
    existing_publication.status = "submitted"
    existing_publication.github_comment_id = 12345
    existing_publication.html_url = (
        "https://github.com/octocat/hello-world/pull/42#issuecomment-12345"
    )

    service.publication_repository.get_by_test_run_id.return_value = (
        existing_publication
    )

    service.github_service.create_pull_request_comment = AsyncMock()
    service.github_service.update_pull_request_comment = AsyncMock()

    with patch(
        "app.services.github_test_report_publishing_service.decrypt_github_token",
        return_value="decrypted-token",
    ):
        _, _, _, report = service._get_owned_completed_test_run(
            user_id=uuid4(),
            test_run_id=test_run.id,
        )

        payload = service._prepare_publication_payload(
            review=review,
            test_run=test_run,
            report=report,
        )

        existing_publication.request_hash = payload["request_hash"]

        result = await service.publish_test_report(
            user_id=uuid4(),
            test_run_id=test_run.id,
        )

    assert result["status"] == "submitted"
    assert result["github_comment_id"] == 12345
    assert result["html_url"] == existing_publication.html_url

    service.github_service.create_pull_request_comment.assert_not_awaited()
    service.github_service.update_pull_request_comment.assert_not_awaited()

    service.publication_repository.claim_for_publishing.assert_not_called()
    service.publication_repository.claim_for_updating.assert_not_called()


@pytest.mark.anyio
async def test_publish_test_report_updates_existing_comment_when_report_changes(
    service,
    owned_test_run,
):
    connection, review, test_run = owned_test_run

    connection.encrypted_access_token = "encrypted-token"

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42

    review.pull_request = pull_request

    existing_publication = MagicMock()
    existing_publication.id = uuid4()
    existing_publication.status = "submitted"
    existing_publication.github_comment_id = 12345
    existing_publication.html_url = (
        "https://github.com/octocat/hello-world/pull/42#issuecomment-12345"
    )
    existing_publication.request_hash = "old-hash"

    service.publication_repository.get_by_test_run_id.return_value = (
        existing_publication
    )
    service.publication_repository.claim_for_updating.return_value = True

    service.github_service.create_pull_request_comment = AsyncMock()
    service.github_service.update_pull_request_comment = AsyncMock(
        return_value={
            "id": 12345,
            "html_url": (
                "https://github.com/octocat/hello-world/pull/42#issuecomment-12345"
            ),
        }
    )

    with patch(
        "app.services.github_test_report_publishing_service.decrypt_github_token",
        return_value="decrypted-token",
    ):
        result = await service.publish_test_report(
            user_id=uuid4(),
            test_run_id=test_run.id,
        )

    assert result["status"] == "submitted"
    assert result["github_comment_id"] == 12345

    service.publication_repository.claim_for_updating.assert_called_once()
    service.github_service.update_pull_request_comment.assert_awaited_once()

    update_call = (
        service.github_service.update_pull_request_comment.call_args.kwargs
    )

    assert update_call["comment_id"] == 12345
    assert update_call["owner"] == "octocat"
    assert update_call["repo"] == "hello-world"

    service.github_service.create_pull_request_comment.assert_not_awaited()
    service.publication_repository.update.assert_called_once()

    update_call = service.publication_repository.update.call_args

    assert update_call.args[0] is existing_publication
    assert update_call.kwargs["status"] == "submitted"
    assert update_call.kwargs["github_comment_id"] == 12345
    assert update_call.kwargs["html_url"].endswith("issuecomment-12345")

    claim_call = (
        service.publication_repository.claim_for_updating.call_args
    )

    assert claim_call.kwargs["request_hash"] != "old-hash"


@pytest.mark.anyio
async def test_publish_test_report_marks_publication_failed_on_http_403(
    service,
    owned_test_run,
):
    connection, review, test_run = owned_test_run

    connection.encrypted_access_token = "encrypted-token"

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42

    review.pull_request = pull_request

    publication = MagicMock()
    publication.id = uuid4()
    publication.status = "pending"
    publication.request_hash = "a" * 64

    service.publication_repository.get_by_test_run_id.return_value = None
    service.publication_repository.create.return_value = publication
    service.publication_repository.claim_for_publishing.return_value = True

    response = httpx.Response(
        403,
        request=httpx.Request(
            "POST",
            "https://api.github.com/repos/octocat/hello-world/issues/42/comments",
        ),
    )

    service.github_service.create_pull_request_comment = AsyncMock(
        side_effect=httpx.HTTPStatusError(
            "Forbidden",
            request=response.request,
            response=response,
        )
    )

    with patch(
        "app.services.github_test_report_publishing_service.decrypt_github_token",
        return_value="decrypted-token",
    ):
        with pytest.raises(
            GitHubTestReportPublishingValidationError,
            match="GitHub rejected the test report",
        ):
            await service.publish_test_report(
                user_id=uuid4(),
                test_run_id=test_run.id,
            )

    service.publication_repository.update.assert_called_once()

    update_call = service.publication_repository.update.call_args

    assert update_call.args[0] is publication
    assert update_call.kwargs["status"] == "failed"

    service.github_service.create_pull_request_comment.assert_awaited_once()


@pytest.mark.anyio
async def test_publish_test_report_marks_publication_unknown_on_http_500(
    service,
    owned_test_run,
):
    connection, review, test_run = owned_test_run

    connection.encrypted_access_token = "encrypted-token"

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42

    review.pull_request = pull_request

    publication = MagicMock()
    publication.id = uuid4()
    publication.status = "pending"
    publication.request_hash = "a" * 64

    service.publication_repository.get_by_test_run_id.return_value = None
    service.publication_repository.create.return_value = publication
    service.publication_repository.claim_for_publishing.return_value = True

    response = httpx.Response(
        500,
        request=httpx.Request(
            "POST",
            "https://api.github.com/repos/octocat/hello-world/issues/42/comments",
        ),
    )

    service.github_service.create_pull_request_comment = AsyncMock(
        side_effect=httpx.HTTPStatusError(
            "Internal Server Error",
            request=response.request,
            response=response,
        )
    )

    with patch(
        "app.services.github_test_report_publishing_service.decrypt_github_token",
        return_value="decrypted-token",
    ):
        with pytest.raises(
            GitHubTestReportPublishingServiceError,
            match="response was uncertain",
        ):
            await service.publish_test_report(
                user_id=uuid4(),
                test_run_id=test_run.id,
            )

    update_call = service.publication_repository.update.call_args

    assert update_call.args[0] is publication
    assert update_call.kwargs["status"] == "unknown"

    service.github_service.create_pull_request_comment.assert_awaited_once()


@pytest.mark.anyio
async def test_publish_test_report_marks_update_unknown_on_http_500(
    service,
    owned_test_run,
):
    connection, review, test_run = owned_test_run

    connection.encrypted_access_token = "encrypted-token"

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42
    review.pull_request = pull_request

    publication = MagicMock()
    publication.id = uuid4()
    publication.status = "submitted"
    publication.github_comment_id = 12345
    publication.html_url = (
        "https://github.com/octocat/hello-world/pull/42#issuecomment-12345"
    )
    publication.request_hash = "old-hash"

    service.publication_repository.get_by_test_run_id.return_value = (
        publication
    )
    service.publication_repository.claim_for_updating.return_value = True

    response = httpx.Response(
        500,
        request=httpx.Request(
            "PATCH",
            "https://api.github.com/repos/octocat/hello-world/issues/comments/12345",
        ),
    )

    service.github_service.update_pull_request_comment = AsyncMock(
        side_effect=httpx.HTTPStatusError(
            "Internal Server Error",
            request=response.request,
            response=response,
        )
    )

    with patch(
        "app.services.github_test_report_publishing_service.decrypt_github_token",
        return_value="decrypted-token",
    ):
        with pytest.raises(
            GitHubTestReportPublishingServiceError,
            match="response was uncertain",
        ):
            await service.publish_test_report(
                user_id=uuid4(),
                test_run_id=test_run.id,
            )

    update_call = service.publication_repository.update.call_args

    assert update_call.args[0] is publication
    assert update_call.kwargs["status"] == "unknown"

    service.github_service.update_pull_request_comment.assert_awaited_once()
    service.github_service.create_pull_request_comment.assert_not_called()


@pytest.mark.anyio
async def test_publish_test_report_marks_publication_unknown_on_network_error(
    service,
    owned_test_run,
):
    connection, review, test_run = owned_test_run

    connection.encrypted_access_token = "encrypted-token"

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42

    review.pull_request = pull_request

    publication = MagicMock()
    publication.id = uuid4()
    publication.status = "pending"
    publication.request_hash = "a" * 64

    service.publication_repository.get_by_test_run_id.return_value = None
    service.publication_repository.create.return_value = publication
    service.publication_repository.claim_for_publishing.return_value = True

    service.github_service.create_pull_request_comment = AsyncMock(
        side_effect=httpx.ConnectError(
            "Connection interrupted"
        )
    )

    with patch(
        "app.services.github_test_report_publishing_service.decrypt_github_token",
        return_value="decrypted-token",
    ):
        with pytest.raises(
            GitHubTestReportPublishingServiceError,
            match="outcome is unknown",
        ):
            await service.publish_test_report(
                user_id=uuid4(),
                test_run_id=test_run.id,
            )

    update_call = service.publication_repository.update.call_args

    assert update_call.args[0] is publication
    assert update_call.kwargs["status"] == "unknown"

    service.github_service.create_pull_request_comment.assert_awaited_once()


@pytest.mark.anyio
async def test_publish_test_report_does_not_retry_when_submission_commit_fails(
    service,
    owned_test_run,
):
    connection, review, test_run = owned_test_run

    connection.encrypted_access_token = "encrypted-token"

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42

    review.pull_request = pull_request

    publication = MagicMock()
    publication.id = uuid4()
    publication.status = "pending"
    publication.request_hash = "a" * 64

    service.publication_repository.get_by_test_run_id.return_value = None
    service.publication_repository.create.return_value = publication
    service.publication_repository.claim_for_publishing.return_value = True

    service.github_service.create_pull_request_comment = AsyncMock(
        return_value={
            "id": 12345,
            "html_url": (
                "https://github.com/octocat/hello-world/pull/42#issuecomment-12345"
            ),
        }
    )

    service.db.commit.side_effect = [
        None,
        None,
        RuntimeError("Database commit failed"),
    ]

    with patch(
        "app.services.github_test_report_publishing_service.decrypt_github_token",
        return_value="decrypted-token",
    ):
        with pytest.raises(
            RuntimeError,
            match="Database commit failed",
        ):
            await service.publish_test_report(
                user_id=uuid4(),
                test_run_id=test_run.id,
            )

    service.github_service.create_pull_request_comment.assert_awaited_once()

    service.publication_repository.update.assert_called_once()

    update_call = service.publication_repository.update.call_args

    assert update_call.kwargs["status"] == "submitted"
    assert update_call.kwargs["github_comment_id"] == 12345

    assert service.db.commit.call_count == 3

@pytest.mark.anyio
async def test_publish_test_report_marks_publication_unknown_on_http_408(
    service,
    owned_test_run,
):
    connection, review, test_run = owned_test_run

    connection.encrypted_access_token = "encrypted-token"

    repository = MagicMock()
    repository.full_name = "octocat/hello-world"

    pull_request = MagicMock()
    pull_request.repository = repository
    pull_request.pr_number = 42

    review.pull_request = pull_request

    publication = MagicMock()
    publication.id = uuid4()
    publication.status = "pending"
    publication.request_hash = "a" * 64

    service.publication_repository.get_by_test_run_id.return_value = None
    service.publication_repository.create.return_value = publication
    service.publication_repository.claim_for_publishing.return_value = True

    response = httpx.Response(
        408,
        request=httpx.Request(
            "POST",
            "https://api.github.com/repos/octocat/hello-world/issues/42/comments",
        ),
    )

    service.github_service.create_pull_request_comment = AsyncMock(
        side_effect=httpx.HTTPStatusError(
            "Request Timeout",
            request=response.request,
            response=response,
        )
    )

    with patch(
        "app.services.github_test_report_publishing_service.decrypt_github_token",
        return_value="decrypted-token",
    ):
        with pytest.raises(
            GitHubTestReportPublishingServiceError,
            match="response was uncertain",
        ):
            await service.publish_test_report(
                user_id=uuid4(),
                test_run_id=test_run.id,
            )

    update_call = service.publication_repository.update.call_args

    assert update_call.args[0] is publication
    assert update_call.kwargs["status"] == "unknown"

    service.github_service.create_pull_request_comment.assert_awaited_once()

