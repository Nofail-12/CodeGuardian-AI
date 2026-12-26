
from types import SimpleNamespace

import pytest

from app.services.github_commit_status_publishing_service import (
    GitHubCommitStatusPublishingService,
    GitHubCommitStatusPublishingValidationError,
    GitHubCommitStatusPublishingAccessError,
)

from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock
from sqlalchemy.exc import IntegrityError


@pytest.fixture
def review():
    return SimpleNamespace(status="completed")


def test_in_progress_review_maps_to_pending(review):
    review.status = "in_progress"

    state, description = (
        GitHubCommitStatusPublishingService._determine_status(
            review,
            [],
        )
    )

    assert state == "pending"
    assert description == "AI code review is in progress."


def test_failed_review_maps_to_error(review):
    review.status = "failed"

    state, description = (
        GitHubCommitStatusPublishingService._determine_status(
            review,
            [],
        )
    )

    assert state == "error"
    assert description == "AI code review could not be completed."


@pytest.mark.parametrize("severity", ["critical", "high"])
def test_serious_findings_map_to_failure(review, severity):
    findings = [SimpleNamespace(severity=severity)]

    state, description = (
        GitHubCommitStatusPublishingService._determine_status(
            review,
            findings,
        )
    )

    assert state == "failure"
    assert "high or critical" in description


@pytest.mark.parametrize("severity", ["medium", "low"])
def test_non_serious_findings_map_to_success(review, severity):
    findings = [SimpleNamespace(severity=severity)]

    state, description = (
        GitHubCommitStatusPublishingService._determine_status(
            review,
            findings,
        )
    )

    assert state == "success"
    assert "without high or critical" in description


def test_review_without_findings_maps_to_success(review):
    state, _ = (
        GitHubCommitStatusPublishingService._determine_status(
            review,
            [],
        )
    )

    assert state == "success"


def test_unsupported_review_status_is_rejected(review):
    review.status = "pending"

    with pytest.raises(
        GitHubCommitStatusPublishingValidationError,
        match="Unsupported code review status",
    ):
        GitHubCommitStatusPublishingService._determine_status(
            review,
            [],
        )


def test_get_owned_review_rejects_missing_github_connection():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.connection_repository = MagicMock()
    service.review_repository = MagicMock()

    service.connection_repository.get_by_user_id.return_value = None

    with pytest.raises(
        GitHubCommitStatusPublishingAccessError,
        match="GitHub connection not found",
    ):
        service._get_owned_review(uuid4(), uuid4())

    service.review_repository.get_by_id_and_connection_id.assert_not_called()


def test_get_owned_review_rejects_inaccessible_review():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.connection_repository = MagicMock()
    service.review_repository = MagicMock()

    connection = SimpleNamespace(id=uuid4())
    service.connection_repository.get_by_user_id.return_value = connection
    service.review_repository.get_by_id_and_connection_id.return_value = None

    with pytest.raises(
        GitHubCommitStatusPublishingAccessError,
        match="access denied",
    ):
        service._get_owned_review(uuid4(), uuid4())


def test_get_owned_review_returns_connection_and_review():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.connection_repository = MagicMock()
    service.review_repository = MagicMock()

    user_id = uuid4()
    review_id = uuid4()
    connection = SimpleNamespace(id=uuid4())
    review = SimpleNamespace(id=review_id)

    service.connection_repository.get_by_user_id.return_value = connection
    service.review_repository.get_by_id_and_connection_id.return_value = review

    result = service._get_owned_review(user_id, review_id)

    assert result == (connection, review)

    service.connection_repository.get_by_user_id.assert_called_once_with(
        user_id
    )
    service.review_repository.get_by_id_and_connection_id.assert_called_once_with(
        review_id=review_id,
        connection_id=connection.id,
    )


@pytest.mark.parametrize(
    "sha",
    [
        "a" * 40,
        "0123456789abcdef0123456789abcdef01234567",
        "ABCDEF0123456789ABCDEF0123456789ABCDEF01",
    ],
)
def test_validate_reviewed_head_sha_accepts_valid_sha(sha):
    review = SimpleNamespace(reviewed_head_sha=sha)

    result = (
        GitHubCommitStatusPublishingService._validate_reviewed_head_sha(
            review
        )
    )

    assert result == sha.lower()


@pytest.mark.parametrize(
    "sha",
    [
        None,
        "",
        "a" * 39,
        "a" * 41,
        "g" * 40,
        12345,
    ],
)
def test_validate_reviewed_head_sha_rejects_invalid_sha(sha):
    review = SimpleNamespace(reviewed_head_sha=sha)

    with pytest.raises(
        GitHubCommitStatusPublishingValidationError,
        match="valid reviewed commit SHA",
    ):
        GitHubCommitStatusPublishingService._validate_reviewed_head_sha(
            review
        )


@pytest.mark.parametrize(
    "status",
    [
        "in_progress",
        "completed",
        "failed",
    ],
)
def test_validate_review_status_accepts_supported_statuses(status):
    review = SimpleNamespace(status=status)

    GitHubCommitStatusPublishingService._validate_review_status(
        review
    )


@pytest.mark.parametrize(
    "status",
    [
        "pending",
        "cancelled",
        "unknown",
        "",
    ],
)
def test_validate_review_status_rejects_unsupported_statuses(status):
    review = SimpleNamespace(status=status)

    with pytest.raises(
        GitHubCommitStatusPublishingValidationError,
        match="Unsupported code review status",
    ):
        GitHubCommitStatusPublishingService._validate_review_status(
            review
        )


def test_prepare_status_payload_for_completed_review_without_findings():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.finding_repository = MagicMock()

    review = SimpleNamespace(
        id=uuid4(),
        status="completed",
        reviewed_head_sha="A" * 40,
    )

    service.finding_repository.get_by_code_review_id.return_value = []

    payload = service._prepare_status_payload(review)

    assert payload == {
        "sha": "a" * 40,
        "state": "success",
        "description": (
            "AI code review completed without high or critical issues."
        ),
        "context": "codeguardian/ai-review",
    }

    service.finding_repository.get_by_code_review_id.assert_called_once_with(
        review.id
    )


def test_prepare_status_payload_for_in_progress_review():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.finding_repository = MagicMock()

    review = SimpleNamespace(
        id=uuid4(),
        status="in_progress",
        reviewed_head_sha="b" * 40,
    )

    payload = service._prepare_status_payload(review)

    assert payload["sha"] == "b" * 40
    assert payload["state"] == "pending"
    assert payload["context"] == service.CONTEXT

    service.finding_repository.get_by_code_review_id.assert_not_called()


def test_prepare_status_payload_for_failed_review():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.finding_repository = MagicMock()

    review = SimpleNamespace(
        id=uuid4(),
        status="failed",
        reviewed_head_sha="c" * 40,
    )

    payload = service._prepare_status_payload(review)

    assert payload["sha"] == "c" * 40
    assert payload["state"] == "error"

    service.finding_repository.get_by_code_review_id.assert_not_called()


def test_calculate_request_hash_is_deterministic():
    payload = {
        "sha": "a" * 40,
        "state": "success",
        "description": "Review completed.",
        "context": "codeguardian/ai-review",
    }

    first_hash = (
        GitHubCommitStatusPublishingService._calculate_request_hash(
            payload
        )
    )
    second_hash = (
        GitHubCommitStatusPublishingService._calculate_request_hash(
            payload
        )
    )

    assert first_hash == second_hash
    assert len(first_hash) == 64


def test_calculate_request_hash_changes_when_payload_changes():
    first_payload = {
        "sha": "a" * 40,
        "state": "success",
        "description": "Review completed.",
        "context": "codeguardian/ai-review",
    }

    second_payload = {
        **first_payload,
        "state": "failure",
    }

    first_hash = (
        GitHubCommitStatusPublishingService._calculate_request_hash(
            first_payload
        )
    )
    second_hash = (
        GitHubCommitStatusPublishingService._calculate_request_hash(
            second_payload
        )
    )

    assert first_hash != second_hash


def test_calculate_request_hash_ignores_dictionary_key_order():
    first_payload = {
        "sha": "a" * 40,
        "state": "success",
        "context": "codeguardian/ai-review",
    }

    second_payload = {
        "context": "codeguardian/ai-review",
        "state": "success",
        "sha": "a" * 40,
    }

    assert (
        GitHubCommitStatusPublishingService._calculate_request_hash(
            first_payload
        )
        ==
        GitHubCommitStatusPublishingService._calculate_request_hash(
            second_payload
        )
    )


def test_reserve_publication_creates_new_record():
    service = GitHubCommitStatusPublishingService(MagicMock())

    service.publication_repository = MagicMock()

    review_id = uuid4()
    sha = "a" * 40
    request_hash = "b" * 64

    payload = {
        "sha": sha,
        "state": "success",
        "description": "Review completed.",
        "context": service.CONTEXT,
    }

    publication = SimpleNamespace(id=uuid4())

    service.publication_repository.get_by_request.return_value = None
    service.publication_repository.create.return_value = publication

    result = service._reserve_publication(
        code_review_id=review_id,
        reviewed_head_sha=sha,
        payload=payload,
        request_hash=request_hash,
    )

    assert result is publication

    service.publication_repository.create.assert_called_once_with(
        code_review_id=review_id,
        reviewed_head_sha=sha,
        context=service.CONTEXT,
        published_state="success",
        description="Review completed.",
        target_url=None,
        request_hash=request_hash,
    )

    service.db.flush.assert_called_once()


def test_reserve_publication_reuses_existing_record():
    service = GitHubCommitStatusPublishingService(MagicMock())

    service.publication_repository = MagicMock()

    review_id = uuid4()
    sha = "a" * 40
    request_hash = "b" * 64

    payload = {
        "sha": sha,
        "state": "success",
        "description": "Review completed.",
        "context": service.CONTEXT,
    }

    publication = SimpleNamespace(id=uuid4())

    service.publication_repository.get_by_request.return_value = publication

    result = service._reserve_publication(
        code_review_id=review_id,
        reviewed_head_sha=sha,
        payload=payload,
        request_hash=request_hash,
    )

    assert result is publication

    service.publication_repository.create.assert_not_called()
    service.db.flush.assert_not_called()


def test_reserve_publication_recovers_concurrent_creation():
    service = GitHubCommitStatusPublishingService(MagicMock())

    service.publication_repository = MagicMock()

    review_id = uuid4()
    sha = "a" * 40
    request_hash = "b" * 64

    payload = {
        "sha": sha,
        "state": "success",
        "description": "Review completed.",
        "context": service.CONTEXT,
    }

    publication = SimpleNamespace(id=uuid4())

    service.publication_repository.get_by_request.side_effect = [
        None,
        publication,
    ]

    service.publication_repository.create.side_effect = IntegrityError(
        "INSERT",
        {},
        Exception("Duplicate reservation"),
    )

    result = service._reserve_publication(
        code_review_id=review_id,
        reviewed_head_sha=sha,
        payload=payload,
        request_hash=request_hash,
    )

    assert result is publication
    service.db.rollback.assert_called_once()
    assert service.publication_repository.get_by_request.call_count == 2


def test_reserve_publication_rejects_unconfirmed_integrity_error():
    service = GitHubCommitStatusPublishingService(MagicMock())

    service.publication_repository = MagicMock()

    review_id = uuid4()
    sha = "a" * 40
    request_hash = "b" * 64

    payload = {
        "sha": sha,
        "state": "success",
        "description": "Review completed.",
        "context": service.CONTEXT,
    }

    service.publication_repository.get_by_request.return_value = None

    service.publication_repository.create.side_effect = IntegrityError(
        "INSERT",
        {},
        Exception("Database integrity error"),
    )

    with pytest.raises(
        GitHubCommitStatusPublishingValidationError,
        match="could not be confirmed",
    ):
        service._reserve_publication(
            code_review_id=review_id,
            reviewed_head_sha=sha,
            payload=payload,
            request_hash=request_hash,
        )

    service.db.rollback.assert_called_once()


def test_validate_publication_state_accepts_pending():
    service = GitHubCommitStatusPublishingService(MagicMock())
    publication = SimpleNamespace(status="pending")

    service._validate_publication_state(publication)


def test_validate_publication_state_accepts_submitted():
    service = GitHubCommitStatusPublishingService(MagicMock())
    publication = SimpleNamespace(status="submitted")

    service._validate_publication_state(publication)


@pytest.mark.parametrize("status", ["publishing", "unknown"])
def test_validate_publication_state_rejects_uncertain_statuses(status):
    service = GitHubCommitStatusPublishingService(MagicMock())
    publication = SimpleNamespace(status=status)

    with pytest.raises(
        GitHubCommitStatusPublishingValidationError,
        match="Manual reconciliation is required",
    ):
        service._validate_publication_state(publication)


def test_validate_publication_state_rejects_failed():
    service = GitHubCommitStatusPublishingService(MagicMock())
    publication = SimpleNamespace(status="failed")

    with pytest.raises(
        GitHubCommitStatusPublishingValidationError,
        match="Manual recovery is required",
    ):
        service._validate_publication_state(publication)


def test_validate_publication_state_rejects_unsupported_status():
    service = GitHubCommitStatusPublishingService(MagicMock())
    publication = SimpleNamespace(status="cancelled")

    with pytest.raises(
        GitHubCommitStatusPublishingValidationError,
        match="unsupported status",
    ):
        service._validate_publication_state(publication)


def test_claim_publication_commits_successful_claim():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.publication_repository = MagicMock()

    publication = SimpleNamespace(id=uuid4())

    service.publication_repository.claim_for_publishing.return_value = True

    service._claim_publication(publication)

    service.publication_repository.claim_for_publishing.assert_called_once()

    service.db.commit.assert_called_once()
    service.db.rollback.assert_not_called()


def test_claim_publication_rolls_back_when_claim_fails():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.publication_repository = MagicMock()

    publication = SimpleNamespace(id=uuid4())

    service.publication_repository.claim_for_publishing.return_value = False

    with pytest.raises(
        GitHubCommitStatusPublishingValidationError,
        match="could not be claimed",
    ):
        service._claim_publication(publication)

    service.db.rollback.assert_called_once()
    service.db.commit.assert_not_called()


def test_claim_publication_propagates_database_commit_failure():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.publication_repository = MagicMock()

    publication = SimpleNamespace(id=uuid4())

    service.publication_repository.claim_for_publishing.return_value = True
    service.db.commit.side_effect = RuntimeError("Database commit failed")

    with pytest.raises(RuntimeError, match="Database commit failed"):
        service._claim_publication(publication)

    service.db.rollback.assert_not_called()


def test_mark_publication_submitted_persists_github_response():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.publication_repository = MagicMock()

    publication = SimpleNamespace(id=uuid4())

    service._mark_publication_submitted(
        publication,
        github_status_id=12345,
        github_status_url="https://api.github.com/repos/example/repo/statuses/12345",
    )

    update_call = service.publication_repository.update.call_args

    assert update_call.args[0] is publication
    assert update_call.kwargs["status"] == "submitted"
    assert update_call.kwargs["github_status_id"] == 12345
    assert update_call.kwargs["github_status_url"] == (
        "https://api.github.com/repos/example/repo/statuses/12345"
    )
    assert update_call.kwargs["completed_at"] is not None

    service.db.commit.assert_called_once()


def test_mark_publication_failed_persists_failure():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.publication_repository = MagicMock()

    publication = SimpleNamespace(id=uuid4())

    service._mark_publication_failed(publication)

    update_call = service.publication_repository.update.call_args

    assert update_call.args[0] is publication
    assert update_call.kwargs["status"] == "failed"
    assert update_call.kwargs["completed_at"] is not None

    service.db.commit.assert_called_once()


def test_mark_publication_unknown_persists_uncertain_outcome():
    service = GitHubCommitStatusPublishingService(MagicMock())
    service.publication_repository = MagicMock()

    publication = SimpleNamespace(id=uuid4())

    service._mark_publication_unknown(publication)

    update_call = service.publication_repository.update.call_args

    assert update_call.args[0] is publication
    assert update_call.kwargs["status"] == "unknown"
    assert update_call.kwargs["completed_at"] is not None

    service.db.commit.assert_called_once()


@pytest.mark.anyio
async def test_publish_status_successfully_publishes_to_github(monkeypatch):
    service = GitHubCommitStatusPublishingService(
        MagicMock(),
        github_service=MagicMock(),
    )

    user_id = uuid4()
    review_id = uuid4()
    publication_id = uuid4()

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )

    review = SimpleNamespace(
        id=review_id,
        pull_request=SimpleNamespace(
            pr_number=12,
            repository=SimpleNamespace(
                full_name="owner/repository"
            ),
        ),
    )

    publication = SimpleNamespace(
        id=publication_id,
        status="pending",
    )

    payload = {
        "sha": "a" * 40,
        "state": "success",
        "description": "AI code review completed successfully.",
        "context": "codeguardian/ai-review",
    }

    service._get_owned_review = MagicMock(
        return_value=(connection, review)
    )

    service._prepare_status_payload = MagicMock(
        return_value=payload
    )

    service._reserve_publication = MagicMock(
        return_value=publication
    )

    service._claim_publication = MagicMock()

    service._mark_publication_submitted = MagicMock()

    service.github_service.create_commit_status = AsyncMock(
        return_value={
            "id": 123456,
            "url": "https://api.github.com/repos/owner/repository/statuses/123456",
        }
    )

    monkeypatch.setattr(
        "app.services.github_commit_status_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    result = await service.publish_status(
        user_id=user_id,
        review_id=review_id,
    )

    assert result == {
        "publication_id": str(publication_id),
        "status": "submitted",
        "github_status_id": 123456,
        "github_status_url": (
            "https://api.github.com/repos/owner/repository/statuses/123456"
        ),
    }

    service.github_service.create_commit_status.assert_awaited_once_with(
        access_token="decrypted-token",
        owner="owner",
        repo="repository",
        sha="a" * 40,
        state="success",
        description="AI code review completed successfully.",
        context="codeguardian/ai-review",
    )

    service._claim_publication.assert_called_once_with(publication)

    service._mark_publication_submitted.assert_called_once_with(
        publication,
        github_status_id=123456,
        github_status_url=(
            "https://api.github.com/repos/owner/repository/statuses/123456"
        ),
    )


@pytest.mark.anyio
async def test_publish_status_does_not_duplicate_submitted_publication(
    monkeypatch,
):
    service = GitHubCommitStatusPublishingService(
        MagicMock(),
        github_service=MagicMock(),
    )

    user_id = uuid4()
    review_id = uuid4()
    publication_id = uuid4()

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )

    review = SimpleNamespace(
        id=review_id,
        pull_request=SimpleNamespace(
            pr_number=12,
            repository=SimpleNamespace(
                full_name="owner/repository"
            ),
        ),
    )

    publication = SimpleNamespace(
        id=publication_id,
        status="submitted",
        github_status_id=123456,
        github_status_url="https://api.github.com/repos/owner/repository/statuses/123456",
    )

    payload = {
        "sha": "a" * 40,
        "state": "success",
        "description": "AI code review completed successfully.",
        "context": "codeguardian/ai-review",
    }

    service._get_owned_review = MagicMock(
        return_value=(connection, review)
    )
    service._prepare_status_payload = MagicMock(
        return_value=payload
    )
    service._calculate_request_hash = MagicMock(
        return_value="request-hash"
    )
    service._reserve_publication = MagicMock(
        return_value=publication
    )
    service._validate_publication_state = MagicMock()
    service._claim_publication = MagicMock()

    monkeypatch.setattr(
        "app.services.github_commit_status_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    result = await service.publish_status(
        user_id=user_id,
        review_id=review_id,
    )

    assert result["status"] == "submitted"
    assert result["github_status_id"] == 123456

    service.github_service.create_commit_status.assert_not_called()
    service._claim_publication.assert_not_called()


@pytest.mark.anyio
async def test_publish_status_marks_publication_failed_on_http_403(
    monkeypatch,
):
    import httpx

    from app.services.github_commit_status_publishing_service import (
        GitHubCommitStatusPublishingValidationError,
    )

    service = GitHubCommitStatusPublishingService(
        MagicMock(),
        github_service=MagicMock(),
    )

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )

    review = SimpleNamespace(
        id=uuid4(),
        pull_request=SimpleNamespace(
            pr_number=12,
            repository=SimpleNamespace(
                full_name="owner/repository"
            ),
        ),
    )

    publication = SimpleNamespace(
        id=uuid4(),
        status="pending",
    )

    service._get_owned_review = MagicMock(
        return_value=(connection, review)
    )
    service._prepare_status_payload = MagicMock(
        return_value={
            "sha": "a" * 40,
            "state": "success",
            "description": "AI code review completed successfully.",
            "context": "codeguardian/ai-review",
        }
    )
    service._reserve_publication = MagicMock(
        return_value=publication
    )
    service._claim_publication = MagicMock()

    service._mark_publication_failed = MagicMock()
    service._mark_publication_unknown = MagicMock()

    request = httpx.Request(
        "POST",
        "https://api.github.com/repos/owner/repository/statuses/" + "a" * 40,
    )
    response = httpx.Response(403, request=request)

    service.github_service.create_commit_status = AsyncMock(
        side_effect=httpx.HTTPStatusError(
            "Forbidden",
            request=request,
            response=response,
        )
    )

    monkeypatch.setattr(
        "app.services.github_commit_status_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    with pytest.raises(
        GitHubCommitStatusPublishingValidationError,
        match="HTTP 403",
    ):
        await service.publish_status(
            user_id=uuid4(),
            review_id=review.id,
        )

    service._mark_publication_failed.assert_called_once_with(
        publication
    )
    service._mark_publication_unknown.assert_not_called()


@pytest.mark.anyio
async def test_publish_status_marks_publication_unknown_on_http_500(
    monkeypatch,
):
    import httpx

    from app.services.github_commit_status_publishing_service import (
        GitHubCommitStatusPublishingServiceError,
    )

    service = GitHubCommitStatusPublishingService(
        MagicMock(),
        github_service=MagicMock(),
    )

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )

    review = SimpleNamespace(
        id=uuid4(),
        pull_request=SimpleNamespace(
            pr_number=12,
            repository=SimpleNamespace(
                full_name="owner/repository"
            ),
        ),
    )

    publication = SimpleNamespace(
        id=uuid4(),
        status="pending",
    )

    service._get_owned_review = MagicMock(
        return_value=(connection, review)
    )
    service._prepare_status_payload = MagicMock(
        return_value={
            "sha": "a" * 40,
            "state": "success",
            "description": "AI code review completed successfully.",
            "context": "codeguardian/ai-review",
        }
    )
    service._reserve_publication = MagicMock(
        return_value=publication
    )
    service._claim_publication = MagicMock()

    service._mark_publication_failed = MagicMock()
    service._mark_publication_unknown = MagicMock()

    request = httpx.Request(
        "POST",
        "https://api.github.com/repos/owner/repository/statuses/" + "a" * 40,
    )
    response = httpx.Response(500, request=request)

    service.github_service.create_commit_status = AsyncMock(
        side_effect=httpx.HTTPStatusError(
            "Internal Server Error",
            request=request,
            response=response,
        )
    )

    monkeypatch.setattr(
        "app.services.github_commit_status_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    with pytest.raises(
        GitHubCommitStatusPublishingServiceError,
        match="uncertain",
    ):
        await service.publish_status(
            user_id=uuid4(),
            review_id=review.id,
        )

    service._mark_publication_unknown.assert_called_once_with(
        publication
    )
    service._mark_publication_failed.assert_not_called()


@pytest.mark.anyio
async def test_publish_status_marks_publication_unknown_on_network_error(
    monkeypatch,
):
    import httpx

    from app.services.github_commit_status_publishing_service import (
        GitHubCommitStatusPublishingServiceError,
    )

    service = GitHubCommitStatusPublishingService(
        MagicMock(),
        github_service=MagicMock(),
    )

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )

    review = SimpleNamespace(
        id=uuid4(),
        pull_request=SimpleNamespace(
            pr_number=12,
            repository=SimpleNamespace(
                full_name="owner/repository"
            ),
        ),
    )

    publication = SimpleNamespace(
        id=uuid4(),
        status="pending",
    )

    service._get_owned_review = MagicMock(
        return_value=(connection, review)
    )
    service._prepare_status_payload = MagicMock(
        return_value={
            "sha": "a" * 40,
            "state": "success",
            "description": "AI code review completed successfully.",
            "context": "codeguardian/ai-review",
        }
    )
    service._reserve_publication = MagicMock(
        return_value=publication
    )
    service._claim_publication = MagicMock()

    service._mark_publication_failed = MagicMock()
    service._mark_publication_unknown = MagicMock()

    service.github_service.create_commit_status = AsyncMock(
        side_effect=httpx.ConnectError(
            "Connection failed"
        )
    )

    monkeypatch.setattr(
        "app.services.github_commit_status_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    with pytest.raises(
        GitHubCommitStatusPublishingServiceError,
        match="unknown",
    ):
        await service.publish_status(
            user_id=uuid4(),
            review_id=review.id,
        )

    service._mark_publication_unknown.assert_called_once_with(
        publication
    )
    service._mark_publication_failed.assert_not_called()


@pytest.mark.anyio
async def test_publish_status_marks_publication_unknown_on_http_408(
    monkeypatch,
):
    import httpx

    from app.services.github_commit_status_publishing_service import (
        GitHubCommitStatusPublishingServiceError,
    )

    service = GitHubCommitStatusPublishingService(
        MagicMock(),
        github_service=MagicMock(),
    )

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )

    review = SimpleNamespace(
        id=uuid4(),
        pull_request=SimpleNamespace(
            pr_number=12,
            repository=SimpleNamespace(
                full_name="owner/repository"
            ),
        ),
    )

    publication = SimpleNamespace(
        id=uuid4(),
        status="pending",
    )

    service._get_owned_review = MagicMock(
        return_value=(connection, review)
    )
    service._prepare_status_payload = MagicMock(
        return_value={
            "sha": "a" * 40,
            "state": "success",
            "description": "AI code review completed successfully.",
            "context": "codeguardian/ai-review",
        }
    )
    service._reserve_publication = MagicMock(
        return_value=publication
    )
    service._claim_publication = MagicMock()

    service._mark_publication_unknown = MagicMock()
    service._mark_publication_failed = MagicMock()

    request = httpx.Request(
        "POST",
        "https://api.github.com/repos/owner/repository/statuses/" + "a" * 40,
    )
    response = httpx.Response(408, request=request)

    service.github_service.create_commit_status = AsyncMock(
        side_effect=httpx.HTTPStatusError(
            "Request Timeout",
            request=request,
            response=response,
        )
    )

    monkeypatch.setattr(
        "app.services.github_commit_status_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    with pytest.raises(
        GitHubCommitStatusPublishingServiceError,
        match="uncertain",
    ):
        await service.publish_status(
            user_id=uuid4(),
            review_id=review.id,
        )

    service._mark_publication_unknown.assert_called_once_with(
        publication
    )
    service._mark_publication_failed.assert_not_called()


@pytest.mark.anyio
async def test_publish_status_does_not_retry_when_database_commit_fails(
    monkeypatch,
):
    service_db = MagicMock()
    service_db.commit.side_effect = RuntimeError(
        "Database unavailable"
    )

    service = GitHubCommitStatusPublishingService(
        service_db,
        github_service=MagicMock(),
    )

    connection = SimpleNamespace(
        encrypted_access_token="encrypted-token"
    )

    review = SimpleNamespace(
        id=uuid4(),
        pull_request=SimpleNamespace(
            pr_number=12,
            repository=SimpleNamespace(
                full_name="owner/repository"
            ),
        ),
    )

    publication = SimpleNamespace(
        id=uuid4(),
        status="pending",
    )

    service._get_owned_review = MagicMock(
        return_value=(connection, review)
    )
    service._prepare_status_payload = MagicMock(
        return_value={
            "sha": "a" * 40,
            "state": "success",
            "description": "AI code review completed successfully.",
            "context": "codeguardian/ai-review",
        }
    )
    service._reserve_publication = MagicMock(
        return_value=publication
    )
    service._claim_publication = MagicMock()

    service.github_service.create_commit_status = AsyncMock(
        return_value={
            "id": 123456,
            "url": "https://api.github.com/repos/owner/repository/statuses/123456",
        }
    )

    monkeypatch.setattr(
        "app.services.github_commit_status_publishing_service.decrypt_github_token",
        lambda token: "decrypted-token",
    )

    with pytest.raises(
        RuntimeError,
        match="Database unavailable",
    ):
        await service.publish_status(
            user_id=uuid4(),
            review_id=review.id,
        )

    service.github_service.create_commit_status.assert_awaited_once()
