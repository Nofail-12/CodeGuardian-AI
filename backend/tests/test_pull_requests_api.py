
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


def test_sync_pull_requests_requires_authentication(client):
    response = client.post("/api/v1/pull-requests/sync")

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or missing authentication token."
    )


def test_sync_successfully_returns_pull_requests(
    authenticated_client,
):
    client, user = authenticated_client

    repository_id = uuid4()

    pull_requests = [
        SimpleNamespace(
            id=uuid4(),
            github_pr_id=940001,
            pr_number=1,
            title="Add authentication",
            state="open",
            head_sha="head_sha_1",
            base_sha="base_sha_1",
            repository_id=repository_id,
        ),
        SimpleNamespace(
            id=uuid4(),
            github_pr_id=940002,
            pr_number=2,
            title="Fix database issue",
            state="merged",
            head_sha="head_sha_2",
            base_sha="base_sha_2",
            repository_id=repository_id,
        ),
    ]

    with patch(
        "app.api.v1.endpoints.pull_requests.PullRequestSyncService"
    ) as mock_service:
        mock_service.return_value.sync_user_pull_requests = (
            AsyncMock(return_value=pull_requests)
        )

        response = client.post("/api/v1/pull-requests/sync")

    assert response.status_code == 200

    data = response.json()

    assert data["message"] == (
        "Pull requests synchronized successfully."
    )
    assert data["total"] == 2
    assert len(data["pull_requests"]) == 2

    assert data["pull_requests"][0]["title"] == (
        "Add authentication"
    )
    assert data["pull_requests"][0]["state"] == "open"

    assert data["pull_requests"][1]["title"] == (
        "Fix database issue"
    )
    assert data["pull_requests"][1]["state"] == "merged"

    mock_service.return_value.sync_user_pull_requests.assert_awaited_once_with(
        user.id
    )


def test_sync_handles_missing_github_connection(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.pull_requests.PullRequestSyncService"
    ) as mock_service:
        mock_service.return_value.sync_user_pull_requests = (
            AsyncMock(
                side_effect=ValueError(
                    "GitHub OAuth connection not found."
                )
            )
        )

        response = client.post("/api/v1/pull-requests/sync")

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "GitHub OAuth connection not found."
    )


def test_sync_handles_github_api_failure(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.pull_requests.PullRequestSyncService"
    ) as mock_service:
        mock_service.return_value.sync_user_pull_requests = (
            AsyncMock(
                side_effect=RuntimeError("GitHub API failure")
            )
        )

        response = client.post("/api/v1/pull-requests/sync")

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Unable to synchronize GitHub pull requests."
    )
