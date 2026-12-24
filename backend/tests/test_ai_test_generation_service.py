
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from app.schemas.ai_test_generation import (
    AITestGenerationResponse,
)
from app.services.ai_test_generation_service import (
    AITestGenerationAccessError,
    AITestGenerationService,
    AITestGenerationServiceError,
    AITestGenerationValidationError,
)
from app.services.gemini_provider import GeminiUnavailableError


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
    return AITestGenerationResponse(
        summary="Generated authentication unit tests.",
        tests=[
            {
                "file_path": "tests/test_auth.py",
                "test_code": (
                    "def test_authentication_example():\n"
                    "    assert 1 + 1 == 2\n"
                ),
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
    provider.generate_tests = AsyncMock(
        return_value=create_ai_response()
    )
    return provider


@pytest.fixture
def service(
    mock_db,
    mock_diff_service,
    mock_provider,
):
    instance = AITestGenerationService(
        mock_db,
        diff_service=mock_diff_service,
        provider=mock_provider,
    )

    instance.connection_repository = MagicMock()
    instance.review_repository = MagicMock()
    instance.generated_test_repository = MagicMock()

    instance.connection_repository.get_by_user_id.return_value = (
        SimpleNamespace(id=uuid4())
    )

    instance.review_repository.get_by_id_and_connection_id.return_value = (
        SimpleNamespace(
            id=uuid4(),
            pull_request_id=uuid4(),
            status="completed",
            summary="Original review summary",
        )
    )

    instance.generated_test_repository.create_many.return_value = [
        SimpleNamespace(
            id=uuid4(),
            file_path="tests/test_auth.py",
            status="generated",
        )
    ]

    return instance


@pytest.mark.anyio
async def test_generate_tests_success(
    service,
    mock_db,
    mock_diff_service,
    mock_provider,
):
    user_id = uuid4()
    connection = service.connection_repository.get_by_user_id.return_value
    review = (
        service.review_repository
        .get_by_id_and_connection_id.return_value
    )

    result = await service.generate_tests(
        user_id=user_id,
        review_id=review.id,
    )

    service.connection_repository.get_by_user_id.assert_called_once_with(
        user_id
    )

    service.review_repository.get_by_id_and_connection_id.assert_called_once_with(
        review_id=review.id,
        connection_id=connection.id,
    )

    mock_diff_service.get_pull_request_diff.assert_awaited_once_with(
        user_id=user_id,
        pull_request_id=review.pull_request_id,
    )

    mock_provider.generate_tests.assert_awaited_once()
    service.generated_test_repository.create_many.assert_called_once()
    mock_db.commit.assert_called_once()
    mock_db.rollback.assert_not_called()

    assert result.review_id == review.id
    assert result.summary == "Generated authentication unit tests."
    assert result.model_name == "gemini-test-model"
    assert len(result.generated_tests) == 1

    # Test generation must not modify the original review.
    assert review.status == "completed"
    assert review.summary == "Original review summary"


@pytest.mark.anyio
async def test_generate_tests_fails_without_github_connection(
    service,
    mock_db,
    mock_provider,
):
    service.connection_repository.get_by_user_id.return_value = None

    with pytest.raises(AITestGenerationAccessError):
        await service.generate_tests(uuid4(), uuid4())

    service.review_repository.get_by_id_and_connection_id.assert_not_called()
    mock_provider.generate_tests.assert_not_called()
    service.generated_test_repository.create_many.assert_not_called()
    mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_generate_tests_rejects_unowned_review(
    service,
    mock_provider,
):
    service.review_repository.get_by_id_and_connection_id.return_value = None

    with pytest.raises(AITestGenerationAccessError):
        await service.generate_tests(uuid4(), uuid4())

    mock_provider.generate_tests.assert_not_called()
    service.generated_test_repository.create_many.assert_not_called()


@pytest.mark.anyio
async def test_generate_tests_rejects_inaccessible_pull_request(
    service,
    mock_db,
    mock_diff_service,
    mock_provider,
):
    mock_diff_service.get_pull_request_diff.side_effect = ValueError(
        "Access denied."
    )

    with pytest.raises(AITestGenerationAccessError):
        await service.generate_tests(uuid4(), uuid4())

    mock_provider.generate_tests.assert_not_called()
    service.generated_test_repository.create_many.assert_not_called()
    mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_generate_tests_fails_without_analyzable_patches(
    service,
    mock_diff_service,
    mock_db,
    mock_provider,
):
    diff = create_diff()
    diff["files"][0]["patch"] = None
    mock_diff_service.get_pull_request_diff.return_value = diff

    with pytest.raises(
        AITestGenerationServiceError,
        match="No analyzable text patches",
    ):
        await service.generate_tests(uuid4(), uuid4())

    mock_provider.generate_tests.assert_not_called()
    service.generated_test_repository.create_many.assert_not_called()
    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_generate_tests_rolls_back_when_gemini_fails(
    service,
    mock_db,
    mock_provider,
):
    mock_provider.generate_tests.side_effect = GeminiUnavailableError(
        "Gemini service is unavailable."
    )

    with pytest.raises(GeminiUnavailableError):
        await service.generate_tests(uuid4(), uuid4())

    service.generated_test_repository.create_many.assert_not_called()
    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_generate_tests_rejects_invalid_batch(
    service,
    mock_db,
    mock_provider,
):
    response = create_ai_response()

    response.tests[0].test_code = (
        "def test_invalid():\n"
        "    eval('1 + 1')\n"
    )

    mock_provider.generate_tests.return_value = response

    with pytest.raises(AITestGenerationValidationError):
        await service.generate_tests(uuid4(), uuid4())

    service.generated_test_repository.create_many.assert_not_called()
    mock_db.rollback.assert_called_once()
    mock_db.commit.assert_not_called()


@pytest.mark.anyio
async def test_generate_tests_rolls_back_when_persistence_fails(
    service,
    mock_db,
):
    service.generated_test_repository.create_many.side_effect = (
        RuntimeError("Database persistence failed.")
    )

    with pytest.raises(RuntimeError):
        await service.generate_tests(uuid4(), uuid4())

    mock_db.commit.assert_not_called()
    mock_db.rollback.assert_called_once()


@pytest.mark.anyio
async def test_generate_tests_redacts_secrets_before_gemini(
    service,
    mock_diff_service,
    mock_provider,
):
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

    await service.generate_tests(uuid4(), uuid4())

    prompt = mock_provider.generate_tests.await_args.args[0]

    assert secret not in prompt.user_content
    assert "original_patch" not in prompt.user_content
    assert "secrets_detected" not in prompt.user_content
