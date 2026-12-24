
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.main import app
from app.services.ai_test_generation_service import (
    AITestGenerationAccessError,
    AITestGenerationValidationError,
)
from app.services.gemini_provider import GeminiUnavailableError


@pytest.fixture
def client():
    def override_get_db():
        yield None

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def authenticated_client():
    user = SimpleNamespace(id=uuid4())

    def override_get_db():
        yield None

    def override_get_current_user():
        return user

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = (
        override_get_current_user
    )

    with TestClient(app) as test_client:
        yield test_client, user

    app.dependency_overrides.clear()


def create_generated_test():
    return SimpleNamespace(
        id=uuid4(),
        code_review_id=uuid4(),
        file_path="tests/test_auth.py",
        test_code=(
            "def test_authentication():\n"
            "    assert 1 + 1 == 2\n"
        ),
        status="generated",
    )


def test_generate_tests_requires_authentication(client):
    response = client.post(
        f"/api/v1/reviews/{uuid4()}/generate-tests"
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or missing authentication token."
    )


def test_generate_tests_success(authenticated_client):
    client, user = authenticated_client
    review_id = uuid4()
    generated_test = create_generated_test()

    with patch(
        "app.api.v1.endpoints.reviews.AITestGenerationService"
    ) as mock_service:
        mock_service.return_value.generate_tests = AsyncMock(
            return_value=SimpleNamespace(
                review_id=review_id,
                summary="Generated authentication tests.",
                model_name="gemini-test-model",
                generated_tests=[generated_test],
            )
        )

        response = client.post(
            f"/api/v1/reviews/{review_id}/generate-tests"
        )

    assert response.status_code == 201

    data = response.json()

    assert len(data) == 1
    assert data[0]["id"] == str(generated_test.id)
    assert data[0]["code_review_id"] == str(
        generated_test.code_review_id
    )
    assert data[0]["file_path"] == "tests/test_auth.py"
    assert data[0]["status"] == "generated"

    mock_service.return_value.generate_tests.assert_awaited_once_with(
        user_id=user.id,
        review_id=review_id,
    )


def test_generate_tests_returns_404_for_access_denied(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.AITestGenerationService"
    ) as mock_service:
        mock_service.return_value.generate_tests = AsyncMock(
            side_effect=AITestGenerationAccessError(
                "Code review not found or access denied."
            )
        )

        response = client.post(
            f"/api/v1/reviews/{uuid4()}/generate-tests"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Code review not found or access denied."
    )


def test_generate_tests_returns_422_for_validation_failure(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.AITestGenerationService"
    ) as mock_service:
        mock_service.return_value.generate_tests = AsyncMock(
            side_effect=AITestGenerationValidationError(
                "Generated tests failed validation."
            )
        )

        response = client.post(
            f"/api/v1/reviews/{uuid4()}/generate-tests"
        )

    assert response.status_code == 422
    assert response.json()["detail"] == (
        "Generated tests failed safety validation."
    )


def test_generate_tests_returns_502_for_provider_failure(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.AITestGenerationService"
    ) as mock_service:
        mock_service.return_value.generate_tests = AsyncMock(
            side_effect=GeminiUnavailableError(
                "Gemini service is unavailable."
            )
        )

        response = client.post(
            f"/api/v1/reviews/{uuid4()}/generate-tests"
        )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "The AI test generation provider is temporarily unavailable."
    )


def test_get_generated_tests_requires_authentication(client):
    response = client.get(
        f"/api/v1/reviews/{uuid4()}/generated-tests"
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or missing authentication token."
    )


def test_get_generated_tests_success(authenticated_client):
    client, user = authenticated_client
    review_id = uuid4()
    connection = SimpleNamespace(id=uuid4())

    generated_test = create_generated_test()
    generated_test.code_review_id = review_id

    with (
        patch(
            "app.api.v1.endpoints.reviews.GitHubOAuthConnectionRepository"
        ) as mock_connection_repository,
        patch(
            "app.api.v1.endpoints.reviews.CodeReviewRepository"
        ) as mock_review_repository,
        patch(
            "app.api.v1.endpoints.reviews.GeneratedTestRepository"
        ) as mock_generated_test_repository,
    ):
        mock_connection_repository.return_value.get_by_user_id.return_value = (
            connection
        )

        mock_review_repository.return_value.get_by_id_and_connection_id.return_value = (
            SimpleNamespace(id=review_id)
        )

        mock_generated_test_repository.return_value.get_by_code_review_id.return_value = [
            generated_test
        ]

        response = client.get(
            f"/api/v1/reviews/{review_id}/generated-tests"
        )

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 1
    assert data[0]["id"] == str(generated_test.id)
    assert data[0]["code_review_id"] == str(review_id)
    assert data[0]["file_path"] == "tests/test_auth.py"
    assert data[0]["status"] == "generated"

    mock_connection_repository.return_value.get_by_user_id.assert_called_once_with(
        user.id
    )

    mock_review_repository.return_value.get_by_id_and_connection_id.assert_called_once_with(
        review_id=review_id,
        connection_id=connection.id,
    )

    mock_generated_test_repository.return_value.get_by_code_review_id.assert_called_once_with(
        review_id
    )


def test_get_generated_tests_returns_404_without_github_connection(
    authenticated_client,
):
    client, user = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.GitHubOAuthConnectionRepository"
    ) as mock_repository:
        mock_repository.return_value.get_by_user_id.return_value = None

        response = client.get(
            f"/api/v1/reviews/{uuid4()}/generated-tests"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Code review not found."
    )


def test_get_generated_tests_returns_404_for_unowned_review(
    authenticated_client,
):
    client, _ = authenticated_client
    connection = SimpleNamespace(id=uuid4())

    with (
        patch(
            "app.api.v1.endpoints.reviews.GitHubOAuthConnectionRepository"
        ) as mock_connection_repository,
        patch(
            "app.api.v1.endpoints.reviews.CodeReviewRepository"
        ) as mock_review_repository,
        patch(
            "app.api.v1.endpoints.reviews.GeneratedTestRepository"
        ) as mock_generated_test_repository,
    ):
        mock_connection_repository.return_value.get_by_user_id.return_value = (
            connection
        )

        mock_review_repository.return_value.get_by_id_and_connection_id.return_value = (
            None
        )

        response = client.get(
            f"/api/v1/reviews/{uuid4()}/generated-tests"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Code review not found."
    )

    mock_generated_test_repository.return_value.get_by_code_review_id.assert_not_called()
