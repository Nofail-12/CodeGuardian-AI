
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.main import app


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


def test_sync_requires_authentication(client):
    response = client.post("/api/v1/repositories/sync")

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or missing authentication token."
    )


def test_sync_successfully_returns_repositories(
    authenticated_client,
):
    client, user = authenticated_client

    repositories = [
        SimpleNamespace(
            id=uuid4(),
            github_repo_id=123456,
            full_name="test-user/public-repo",
            default_branch="main",
            is_private=False,
        ),
        SimpleNamespace(
            id=uuid4(),
            github_repo_id=123457,
            full_name="test-user/private-repo",
            default_branch="develop",
            is_private=True,
        ),
    ]

    with patch(
        "app.api.v1.endpoints.repositories.RepositorySyncService"
    ) as mock_service:
        mock_service.return_value.sync_user_repositories = (
            AsyncMock(return_value=repositories)
        )

        response = client.post("/api/v1/repositories/sync")

    assert response.status_code == 200

    data = response.json()

    assert data["message"] == (
        "Repositories synchronized successfully."
    )
    assert data["total"] == 2
    assert len(data["repositories"]) == 2

    assert data["repositories"][0]["full_name"] == (
        "test-user/public-repo"
    )
    assert data["repositories"][0]["is_private"] is False

    assert data["repositories"][1]["full_name"] == (
        "test-user/private-repo"
    )
    assert data["repositories"][1]["is_private"] is True

    mock_service.return_value.sync_user_repositories.assert_awaited_once_with(
        user.id
    )


def test_sync_handles_missing_github_connection(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.repositories.RepositorySyncService"
    ) as mock_service:
        mock_service.return_value.sync_user_repositories = (
            AsyncMock(
                side_effect=ValueError(
                    "GitHub OAuth connection not found."
                )
            )
        )

        response = client.post("/api/v1/repositories/sync")

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "GitHub OAuth connection not found."
    )


def test_sync_handles_github_api_failure(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.repositories.RepositorySyncService"
    ) as mock_service:
        mock_service.return_value.sync_user_repositories = (
            AsyncMock(
                side_effect=RuntimeError("GitHub API failure")
            )
        )

        response = client.post("/api/v1/repositories/sync")

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Unable to synchronize GitHub repositories."
    )

def test_get_repositories_requires_authentication(client):
    response = client.get("/api/v1/repositories")

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or missing authentication token."
    )


def test_get_repositories_successfully_returns_user_repositories(
    authenticated_client,
):
    client, user = authenticated_client

    repositories = [
        SimpleNamespace(
            id=uuid4(),
            github_repo_id=123456,
            full_name="test-user/public-repo",
            default_branch="main",
            is_private=False,
        ),
        SimpleNamespace(
            id=uuid4(),
            github_repo_id=123457,
            full_name="test-user/private-repo",
            default_branch="develop",
            is_private=True,
        ),
    ]

    with patch(
        "app.api.v1.endpoints.repositories.RepositorySyncService"
    ) as mock_service:
        mock_service.return_value.get_user_repositories.return_value = (
            repositories
        )

        response = client.get("/api/v1/repositories")

    assert response.status_code == 200

    data = response.json()

    assert data["total"] == 2
    assert len(data["repositories"]) == 2
    assert data["repositories"][0]["full_name"] == (
        "test-user/public-repo"
    )
    assert data["repositories"][1]["is_private"] is True

    mock_service.return_value.get_user_repositories.assert_called_once_with(
        user.id
    )


def test_get_repositories_returns_empty_list(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.repositories.RepositorySyncService"
    ) as mock_service:
        mock_service.return_value.get_user_repositories.return_value = []

        response = client.get("/api/v1/repositories")

    assert response.status_code == 200
    assert response.json() == {
        "total": 0,
        "repositories": [],
    }


def test_get_repositories_handles_missing_github_connection(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.repositories.RepositorySyncService"
    ) as mock_service:
        mock_service.return_value.get_user_repositories.side_effect = (
            ValueError("GitHub OAuth connection not found.")
        )

        response = client.get("/api/v1/repositories")

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "GitHub OAuth connection not found."
    )