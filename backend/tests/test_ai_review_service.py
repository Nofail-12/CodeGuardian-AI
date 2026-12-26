
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock, MagicMock, call

import pytest

from app.services.ai_review_service import AIReviewService, AIReviewServiceError
from app.services.gemini_provider import GeminiUnavailableError
from app.schemas.ai_review import AIReviewResponse
from app.services.ai_review_service import AIReviewService



def create_diff():
    return {
        "pull_request_id": str(uuid4()),
        "pr_number": 12,
        "title": "Improve authentication",
        "repository": "example/project",
        "head_sha": "head123",
        "base_sha": "base123",
        "files": [
            {
                "filename": "app/auth.py",
                "status": "modified",
                "additions": 2,
                "deletions": 0,
                "changes": 2,
                "patch": (
                    "@@ -1,1 +1,3 @@\n"
                    " existing_line()\n"
                    "+first_added_line()\n"
                    "+second_added_line()"
                ),
            }
        ],
    }


def create_ai_response():
    return AIReviewResponse(
        summary="Authentication changes reviewed.",
        findings=[
            {
                "category": "bug",
                "severity": "medium",
                "title": "Missing validation",
                "description": "The new code does not validate the input.",
                "file_path": "app/auth.py",
                "start_line": 2,
                "end_line": 2,
            }
        ],
    )


@pytest.fixture
def mock_db():
    return MagicMock()


@pytest.fixture
def mock_diff_service():
    service = MagicMock()
    service.get_pull_request_diff = AsyncMock(
        return_value=create_diff()
    )
    return service


@pytest.fixture
def mock_provider():
    provider = MagicMock()
    provider.model_name = "gemini-test-model"
    provider.generate_review = AsyncMock(
        return_value=create_ai_response()
    )
    return provider

@pytest.fixture
def mock_status_publisher():
    publisher = MagicMock()
    publisher.publish_status = AsyncMock()
    return publisher

@pytest.fixture
def mock_review_repository():
    repository = MagicMock()
    repository.create.return_value = SimpleNamespace(
        id=uuid4(),
        pull_request_id=uuid4(),
        status="in_progress",
    )
    repository.get_by_id.return_value = SimpleNamespace(
        id=uuid4(),
        status="failed",
    )
    return repository


@pytest.fixture
def mock_finding_repository():
    return MagicMock()


@pytest.mark.anyio
async def test_review_pull_request_success(
    mock_db,
    mock_diff_service,
    mock_provider,
    mock_status_publisher,
):
    user_id = uuid4()
    pull_request_id = uuid4()

    service = AIReviewService(
        mock_db,
        diff_service=mock_diff_service,
        provider=mock_provider,
        status_publisher=mock_status_publisher,
    )

    service.review_repository = MagicMock()
    service.finding_repository = MagicMock()

    review = SimpleNamespace(
        id=uuid4(),
        status="in_progress",
        reviewed_head_sha=None,
    )

    service.review_repository.create.return_value = review
    def update_review(review_object, **updates):
        for field, value in updates.items():
            setattr(review_object, field, value)

        return review_object


    service.review_repository.update.side_effect = update_review

    service.review_repository.get_by_id.return_value = review

    mock_db.refresh.side_effect = lambda instance: None

    result = await service.review_pull_request(
        user_id=user_id,
        pull_request_id=pull_request_id,
    )

    mock_diff_service.get_pull_request_diff.assert_awaited_once_with(
        user_id=user_id,
        pull_request_id=pull_request_id,
    )

    mock_provider.generate_review.assert_awaited_once()

    service.finding_repository.create_many.assert_called_once()

    assert result is review
    assert review.status == "completed"

    service.review_repository.create.assert_called_once_with(
        pull_request_id=pull_request_id,
        status="in_progress",
        reviewed_head_sha="head123",
    )
    assert review.summary == "Authentication changes reviewed."
    assert review.model_name == "gemini-test-model"
    assert review.completed_at is not None

    assert mock_db.commit.call_count == 2

    assert mock_status_publisher.publish_status.await_count == 2

    mock_status_publisher.publish_status.assert_has_awaits(
        [
            call(user_id=user_id, review_id=review.id),
            call(user_id=user_id, review_id=review.id),
        ]
    )


@pytest.mark.anyio
async def test_review_pull_request_marks_review_failed_when_provider_fails(
    mock_db,
    mock_diff_service,
    mock_provider,
    mock_status_publisher,
):
    user_id = uuid4()
    pull_request_id = uuid4()

    review = SimpleNamespace(
        id=uuid4(),
        status="in_progress",
        summary=None,
        model_name=None,
        completed_at=None,
    )

    mock_provider.generate_review.side_effect = GeminiUnavailableError(
        "Gemini service is unavailable."
    )

    service = AIReviewService(
        mock_db,
        diff_service=mock_diff_service,
        provider=mock_provider,
        status_publisher=mock_status_publisher,
    )
    service.review_repository = MagicMock()

    def update_review(review_object, **updates):
        for field, value in updates.items():
            setattr(review_object, field, value)
        return review_object

    service.review_repository.create.return_value = review
    service.review_repository.update.side_effect = update_review
    service.review_repository.get_by_id.return_value = review

    service.finding_repository = MagicMock()

    with pytest.raises(GeminiUnavailableError):
        await service.review_pull_request(
            user_id=user_id,
            pull_request_id=pull_request_id,
        )

    assert review.status == "failed"
    assert review.completed_at is not None
    service.finding_repository.create_many.assert_not_called()
    assert mock_db.rollback.call_count >= 1

    assert mock_status_publisher.publish_status.await_count == 2

    mock_status_publisher.publish_status.assert_has_awaits(
        [
            call(user_id=user_id, review_id=review.id),
            call(user_id=user_id, review_id=review.id),
        ]
    )

@pytest.mark.anyio
async def test_review_pull_request_marks_review_failed_for_invalid_findings(
    mock_db, mock_diff_service, mock_provider
):
    user_id = uuid4()
    pull_request_id = uuid4()

    review = SimpleNamespace(
        id=uuid4(),
        status="in_progress",
        summary=None,
        model_name=None,
        completed_at=None,
    )

    invalid_response = AIReviewResponse(
        summary="Invalid finding test.",
        findings=[
            {
                "category": "bug",
                "severity": "high",
                "title": "Invalid line reference",
                "description": "This finding references a line not added in the PR.",
                "file_path": "app/auth.py",
                "start_line": 1,
                "end_line": 1,
            }
        ],
    )

    mock_provider.generate_review.return_value = invalid_response

    service = AIReviewService(
        mock_db,
        diff_service=mock_diff_service,
        provider=mock_provider,
    )
    service.review_repository = MagicMock()

    def update_review(review_object, **updates):
        for field, value in updates.items():
            setattr(review_object, field, value)
        return review_object

    service.review_repository.create.return_value = review
    service.review_repository.update.side_effect = update_review
    service.review_repository.get_by_id.return_value = review
    service.finding_repository = MagicMock()

    with pytest.raises(ValueError):
        await service.review_pull_request(
            user_id=user_id,
            pull_request_id=pull_request_id,
        )

    assert review.status == "failed"
    assert review.completed_at is not None
    service.finding_repository.create_many.assert_not_called()
    assert mock_db.rollback.call_count >= 1

@pytest.mark.anyio
async def test_review_pull_request_fails_when_no_analyzable_patches_exist(
    mock_db, mock_diff_service, mock_provider
):
    user_id = uuid4()
    pull_request_id = uuid4()

    diff = create_diff()
    diff["files"][0]["patch"] = None
    mock_diff_service.get_pull_request_diff.return_value = diff

    review = SimpleNamespace(
        id=uuid4(),
        status="in_progress",
        summary=None,
        model_name=None,
        completed_at=None,
    )

    service = AIReviewService(
        mock_db,
        diff_service=mock_diff_service,
        provider=mock_provider,
    )
    service.review_repository = MagicMock()

    def update_review(review_object, **updates):
        for field, value in updates.items():
            setattr(review_object, field, value)
        return review_object

    service.review_repository.create.return_value = review
    service.review_repository.update.side_effect = update_review
    service.review_repository.get_by_id.return_value = review
    service.finding_repository = MagicMock()

    with pytest.raises(AIReviewServiceError, match="No analyzable text patches"):
        await service.review_pull_request(
            user_id=user_id,
            pull_request_id=pull_request_id,
        )

    assert review.status == "failed"
    assert review.completed_at is not None
    mock_provider.generate_review.assert_not_called()
    service.finding_repository.create_many.assert_not_called()
    assert mock_db.rollback.call_count >= 1

@pytest.mark.anyio
async def test_review_prompt_never_exposes_original_secrets(
    mock_db, mock_diff_service, mock_provider
):
    user_id = uuid4()
    pull_request_id = uuid4()
    secret = "super-secret-value"

    diff = create_diff()
    diff["files"][0]["patch"] = (
        "@@ -1,1 +1,2 @@\n"
        " existing_line()\n"
        f'+password = "{secret}"'
    )
    diff["files"][0]["additions"] = 1
    diff["files"][0]["changes"] = 1

    mock_diff_service.get_pull_request_diff.return_value = diff

    mock_provider.generate_review.return_value = AIReviewResponse(
        summary="Review completed.",
        findings=[],
    )

    review = SimpleNamespace(
        id=uuid4(),
        status="in_progress",
        summary=None,
        model_name=None,
        completed_at=None,
    )

    service = AIReviewService(
        mock_db,
        diff_service=mock_diff_service,
        provider=mock_provider,
    )
    service.review_repository = MagicMock()

    def update_review(review_object, **updates):
        for field, value in updates.items():
            setattr(review_object, field, value)
        return review_object

    service.review_repository.create.return_value = review
    service.review_repository.update.side_effect = update_review
    service.finding_repository = MagicMock()

    await service.review_pull_request(
        user_id=user_id,
        pull_request_id=pull_request_id,
    )

    prompt = mock_provider.generate_review.await_args.args[0]
    prompt_content = prompt.user_content

    assert secret not in prompt_content
    assert "original_patch" not in prompt_content
    assert "secrets_detected" not in prompt_content
    assert review.status == "completed"

@pytest.mark.anyio
async def test_review_succeeds_when_github_status_publishing_fails(
    mock_db,
    mock_diff_service,
    mock_provider,
    mock_status_publisher,
):
    user_id = uuid4()
    pull_request_id = uuid4()

    mock_status_publisher.publish_status.side_effect = RuntimeError(
        "GitHub API unavailable."
    )

    review = SimpleNamespace(
        id=uuid4(),
        status="in_progress",
        summary=None,
        model_name=None,
        completed_at=None,
    )

    service = AIReviewService(
        mock_db,
        diff_service=mock_diff_service,
        provider=mock_provider,
        status_publisher=mock_status_publisher,
    )

    service.review_repository = MagicMock()
    service.finding_repository = MagicMock()

    def update_review(review_object, **updates):
        for field, value in updates.items():
            setattr(review_object, field, value)
        return review_object

    service.review_repository.create.return_value = review
    service.review_repository.update.side_effect = update_review
    service.review_repository.get_by_id.return_value = review

    result = await service.review_pull_request(
        user_id=user_id,
        pull_request_id=pull_request_id,
    )

    assert result is review
    assert review.status == "completed"
    assert mock_status_publisher.publish_status.await_count == 2
    assert mock_db.rollback.call_count >= 2