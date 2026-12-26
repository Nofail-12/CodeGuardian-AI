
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


def test_get_pull_request_diff_requires_authentication(client):
    pull_request_id = uuid4()

    response = client.get(
        f"/api/v1/pull-requests/{pull_request_id}/diff"
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or missing authentication token."
    )


def test_get_pull_request_diff_success(authenticated_client):
    client, user = authenticated_client
    pull_request_id = uuid4()

    expected_result = {
        "pull_request_id": str(pull_request_id),
        "pr_number": 12,
        "title": "Add authentication",
        "repository": "test-user/test-repo",
        "head_sha": "head_sha_123",
        "base_sha": "base_sha_123",
        "total_files": 2,
        "total_additions": 30,
        "total_deletions": 3,
        "files": [
            {
                "filename": "app/auth.py",
                "status": "modified",
                "additions": 10,
                "deletions": 3,
                "changes": 13,
                "patch": "@@ -1,3 +1,10 @@",
            },
            {
                "filename": "tests/test_auth.py",
                "status": "added",
                "additions": 20,
                "deletions": 0,
                "changes": 20,
                "patch": "@@ -0,0 +1,20 @@",
            },
        ],
    }

    with patch(
        "app.api.v1.endpoints.pull_requests.PullRequestDiffService"
    ) as mock_service:
        mock_service.return_value.get_pull_request_diff = (
            AsyncMock(return_value=expected_result)
        )

        response = client.get(
            f"/api/v1/pull-requests/{pull_request_id}/diff"
        )

    assert response.status_code == 200
    assert response.json() == expected_result

    mock_service.return_value.get_pull_request_diff.assert_awaited_once_with(
        user_id=user.id,
        pull_request_id=pull_request_id,
    )


def test_get_pull_request_diff_returns_404_for_missing_pr(
    authenticated_client,
):
    client, _ = authenticated_client
    pull_request_id = uuid4()

    with patch(
        "app.api.v1.endpoints.pull_requests.PullRequestDiffService"
    ) as mock_service:
        mock_service.return_value.get_pull_request_diff = (
            AsyncMock(
                side_effect=ValueError(
                    "Pull request not found or access denied."
                )
            )
        )

        response = client.get(
            f"/api/v1/pull-requests/{pull_request_id}/diff"
        )

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "Pull request not found or access denied."
    )


def test_get_pull_request_diff_handles_github_failure(
    authenticated_client,
):
    client, _ = authenticated_client
    pull_request_id = uuid4()

    with patch(
        "app.api.v1.endpoints.pull_requests.PullRequestDiffService"
    ) as mock_service:
        mock_service.return_value.get_pull_request_diff = (
            AsyncMock(
                side_effect=RuntimeError("GitHub API failure")
            )
        )

        response = client.get(
            f"/api/v1/pull-requests/{pull_request_id}/diff"
        )

    assert response.status_code == 502
    assert response.json()["detail"] == (
        "Unable to retrieve pull request diff."
    )

def test_get_pull_requests_requires_authentication(client):
    response = client.get("/api/v1/pull-requests")

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or missing authentication token."
    )


def test_get_pull_requests_success(authenticated_client):
    client, user = authenticated_client

    repository_id = uuid4()

    pull_requests = [
        SimpleNamespace(
            id=uuid4(),
            github_pr_id=950001,
            pr_number=1,
            title="Add authentication",
            state="open",
            head_sha="head_sha_1",
            base_sha="base_sha_1",
            repository_id=repository_id,
        ),
        SimpleNamespace(
            id=uuid4(),
            github_pr_id=950002,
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
        mock_service.return_value.get_user_pull_requests.return_value = (
            pull_requests
        )

        response = client.get("/api/v1/pull-requests")

    assert response.status_code == 200

    data = response.json()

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

    mock_service.return_value.get_user_pull_requests.assert_called_once_with(
        user.id
    )


def test_get_pull_requests_returns_empty_list(
    authenticated_client,
):
    client, user = authenticated_client

    with patch(
        "app.api.v1.endpoints.pull_requests.PullRequestSyncService"
    ) as mock_service:
        mock_service.return_value.get_user_pull_requests.return_value = []

        response = client.get("/api/v1/pull-requests")

    assert response.status_code == 200
    assert response.json() == {
        "total": 0,
        "pull_requests": [],
    }

    mock_service.return_value.get_user_pull_requests.assert_called_once_with(
        user.id
    )


def test_get_pull_requests_handles_missing_connection(
    authenticated_client,
):
    client, _ = authenticated_client

    with patch(
        "app.api.v1.endpoints.pull_requests.PullRequestSyncService"
    ) as mock_service:
        mock_service.return_value.get_user_pull_requests.side_effect = (
            ValueError("GitHub OAuth connection not found.")
        )

        response = client.get("/api/v1/pull-requests")

    assert response.status_code == 404
    assert response.json()["detail"] == (
        "GitHub OAuth connection not found."
    )