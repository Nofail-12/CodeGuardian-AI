
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.main import app

from app.services.github_commit_status_publishing_service import (
    GitHubCommitStatusPublishingAccessError,
    GitHubCommitStatusPublishingServiceError,
    GitHubCommitStatusPublishingValidationError,
)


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


def test_publish_commit_status_requires_authentication(client):
    response = client.post(
        f"/api/v1/reviews/{uuid4()}/publish-status"
    )

    assert response.status_code == 401


def test_publish_commit_status_success(authenticated_client):
    client, user = authenticated_client
    review_id = uuid4()
    publication_id = uuid4()

    service_response = {
        "publication_id": publication_id,
        "status": "submitted",
        "github_status_id": 123456,
        "github_status_url": (
            "https://api.github.com/repos/owner/repository/statuses/123456"
        ),
    }

    with patch(
        "app.api.v1.endpoints.reviews.GitHubCommitStatusPublishingService"
    ) as mock_service:
        mock_service.return_value.publish_status = AsyncMock(
            return_value=service_response
        )

        response = client.post(
            f"/api/v1/reviews/{review_id}/publish-status"
        )

    assert response.status_code == 200

    data = response.json()

    assert data["publication_id"] == str(publication_id)
    assert data["status"] == "submitted"
    assert data["github_status_id"] == 123456
    assert data["github_status_url"] == service_response[
        "github_status_url"
    ]

    mock_service.return_value.publish_status.assert_awaited_once_with(
        user_id=user.id,
        review_id=review_id,
    )

def test_publish_commit_status_returns_404_when_access_denied(
    authenticated_client,
):
    client, _ = authenticated_client
    review_id = uuid4()

    with patch(
        "app.api.v1.endpoints.reviews.GitHubCommitStatusPublishingService"
    ) as mock_service:
        mock_service.return_value.publish_status = AsyncMock(
            side_effect=GitHubCommitStatusPublishingAccessError(
                "Access denied."
            )
        )

        response = client.post(
            f"/api/v1/reviews/{review_id}/publish-status"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Code review not found or access denied."
    )

def test_publish_commit_status_returns_422_on_validation_error(
    authenticated_client,
):
    client, _ = authenticated_client
    review_id = uuid4()

    with patch(
        "app.api.v1.endpoints.reviews.GitHubCommitStatusPublishingService"
    ) as mock_service:
        mock_service.return_value.publish_status = AsyncMock(
            side_effect=GitHubCommitStatusPublishingValidationError(
                "Invalid review status."
            )
        )

        response = client.post(
            f"/api/v1/reviews/{review_id}/publish-status"
        )

    assert response.status_code == 422
    assert response.json()["detail"] == "Invalid review status."

def test_publish_commit_status_returns_502_on_uncertain_outcome(
    authenticated_client,
):
    client, _ = authenticated_client
    review_id = uuid4()

    with patch(
        "app.api.v1.endpoints.reviews.GitHubCommitStatusPublishingService"
    ) as mock_service:
        mock_service.return_value.publish_status = AsyncMock(
            side_effect=GitHubCommitStatusPublishingServiceError(
                "Publication outcome is uncertain."
            )
        )

        response = client.post(
            f"/api/v1/reviews/{review_id}/publish-status"
        )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "GitHub commit status publication outcome is uncertain."
    )