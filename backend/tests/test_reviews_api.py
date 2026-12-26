
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.main import app
from app.services.ai_review_service import (
    AIReviewAccessError,
    AIReviewServiceError,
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


def create_review():
    finding = SimpleNamespace(
        id=uuid4(),
        category="bug",
        severity="medium",
        title="Missing validation",
        description="The new code does not validate input.",
        file_path="app/auth.py",
        start_line=12,
        end_line=12,
    )

    return SimpleNamespace(
        id=uuid4(),
        pull_request_id=uuid4(),
        status="completed",
        summary="Authentication changes reviewed.",
        model_name="gemini-test-model",
        started_at=datetime.now(timezone.utc),
        completed_at=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
        findings=[finding],
    )


def test_review_pull_request_requires_authentication(client):
    response = client.post(
        f"/api/v1/pull-requests/{uuid4()}/review"
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or missing authentication token."
    )


def test_review_pull_request_success(authenticated_client):
    client, user = authenticated_client
    pull_request_id = uuid4()
    review = create_review()

    with patch(
        "app.api.v1.endpoints.reviews.AIReviewService"
    ) as mock_service:
        mock_service.return_value.review_pull_request = AsyncMock(
            return_value=review
        )

        response = client.post(
            f"/api/v1/pull-requests/{pull_request_id}/review"
        )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] == str(review.id)
    assert data["pull_request_id"] == str(review.pull_request_id)
    assert data["status"] == "completed"
    assert data["summary"] == "Authentication changes reviewed."
    assert data["model_name"] == "gemini-test-model"
    assert len(data["findings"]) == 1
    assert data["findings"][0]["title"] == "Missing validation"

    mock_service.return_value.review_pull_request.assert_awaited_once_with(
        user_id=user.id,
        pull_request_id=pull_request_id,
    )


def test_review_pull_request_returns_404_for_access_denied(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.AIReviewService"
    ) as mock_service:
        mock_service.return_value.review_pull_request = AsyncMock(
            side_effect=AIReviewAccessError(
                "Pull request not found or access denied."
            )
        )

        response = client.post(
            f"/api/v1/pull-requests/{uuid4()}/review"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Pull request not found or access denied."
    )


def test_review_pull_request_returns_422_for_review_error(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.AIReviewService"
    ) as mock_service:
        mock_service.return_value.review_pull_request = AsyncMock(
            side_effect=AIReviewServiceError(
                "No analyzable text patches are available."
            )
        )

        response = client.post(
            f"/api/v1/pull-requests/{uuid4()}/review"
        )

    assert response.status_code == 422


def test_review_pull_request_returns_502_for_provider_failure(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.AIReviewService"
    ) as mock_service:
        mock_service.return_value.review_pull_request = AsyncMock(
            side_effect=GeminiUnavailableError(
                "Gemini service is unavailable."
            )
        )

        response = client.post(
            f"/api/v1/pull-requests/{uuid4()}/review"
        )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "The AI review provider is temporarily unavailable."
    )


def test_get_review_requires_authentication(client):
    response = client.get(
        f"/api/v1/reviews/{uuid4()}"
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or missing authentication token."
    )


def test_get_review_success(authenticated_client):
    client, user = authenticated_client
    review = create_review()
    connection = SimpleNamespace(id=uuid4())

    with (
        patch(
            "app.api.v1.endpoints.reviews.GitHubOAuthConnectionRepository"
        ) as mock_connection_repository,
        patch(
            "app.api.v1.endpoints.reviews.CodeReviewRepository"
        ) as mock_review_repository,
    ):
        mock_connection_repository.return_value.get_by_user_id.return_value = (
            connection
        )
        mock_review_repository.return_value.get_by_id_and_connection_id.return_value = (
            review
        )

        response = client.get(
            f"/api/v1/reviews/{review.id}"
        )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == str(review.id)
    assert data["status"] == "completed"
    assert len(data["findings"]) == 1

    mock_connection_repository.return_value.get_by_user_id.assert_called_once_with(
        user.id
    )

    mock_review_repository.return_value.get_by_id_and_connection_id.assert_called_once_with(
        review_id=review.id,
        connection_id=connection.id,
    )


def test_get_review_returns_404_without_github_connection(
    authenticated_client,
):
    client, user = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.GitHubOAuthConnectionRepository"
    ) as mock_repository:
        mock_repository.return_value.get_by_user_id.return_value = None

        response = client.get(
            f"/api/v1/reviews/{uuid4()}"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Review not found."


def test_get_review_returns_404_for_unowned_review(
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
    ):
        mock_connection_repository.return_value.get_by_user_id.return_value = (
            connection
        )
        mock_review_repository.return_value.get_by_id_and_connection_id.return_value = (
            None
        )

        response = client.get(
            f"/api/v1/reviews/{uuid4()}"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == "Review not found."

def test_get_review_history_requires_authentication(client):
    response = client.get("/api/v1/reviews")

    assert response.status_code == 401


def test_get_review_history_success(authenticated_client):
    client, user = authenticated_client
    connection = SimpleNamespace(id=uuid4())
    reviews = [create_review(), create_review()]

    with (
        patch(
            "app.api.v1.endpoints.reviews.GitHubOAuthConnectionRepository"
        ) as mock_connection_repository,
        patch(
            "app.api.v1.endpoints.reviews.CodeReviewRepository"
        ) as mock_review_repository,
    ):
        mock_connection_repository.return_value.get_by_user_id.return_value = (
            connection
        )
        mock_review_repository.return_value.get_by_connection_id.return_value = (
            reviews
        )

        response = client.get("/api/v1/reviews")

    assert response.status_code == 200

    data = response.json()

    assert len(data) == 2
    assert data[0]["status"] == "completed"
    assert len(data[0]["findings"]) == 1

    mock_connection_repository.return_value.get_by_user_id.assert_called_once_with(
        user.id
    )

    mock_review_repository.return_value.get_by_connection_id.assert_called_once_with(
        connection_id=connection.id,
        limit=50,
    )


def test_get_review_history_returns_404_without_connection(
    authenticated_client,
):
    client, user = authenticated_client

    with patch(
        "app.api.v1.endpoints.reviews.GitHubOAuthConnectionRepository"
    ) as mock_repository:
        mock_repository.return_value.get_by_user_id.return_value = None

        response = client.get("/api/v1/reviews")

    assert response.status_code == 404
    assert response.json()["detail"] == "Review history not found."


def test_get_review_history_validates_limit(authenticated_client):
    client, _ = authenticated_client

    response = client.get("/api/v1/reviews?limit=101")

    assert response.status_code == 422