
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.database import get_db
from app.main import app
from app.services.github_oauth_service import GitHubOAuthService


@pytest.fixture
def client():
    def override_get_db():
        yield None

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as test_client:
        yield test_client

    app.dependency_overrides.clear()


def test_callback_rejects_invalid_state(client):
    response = client.get(
        "/api/v1/auth/callback",
        params={
            "code": "test_code",
            "state": "invalid_state",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Invalid or expired OAuth state."


def test_callback_rejects_missing_code(client):
    state = GitHubOAuthService.generate_state()

    client.cookies.set("oauth_state", state)

    response = client.get(
        "/api/v1/auth/callback",
        params={"state": state},
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "Authorization code is missing."


def test_callback_handles_github_authorization_denial(client):
    state = GitHubOAuthService.generate_state()

    client.cookies.set("oauth_state", state)

    response = client.get(
        "/api/v1/auth/callback",
        params={
            "state": state,
            "error": "access_denied",
        },
    )

    assert response.status_code == 400
    assert response.json()["detail"] == (
        "GitHub authorization was not completed."
    )


def test_callback_successfully_authenticates_new_user(client):
    state = GitHubOAuthService.generate_state()
    user_id = uuid4()

    client.cookies.set("oauth_state", state)

    github_profile = {
        "id": 12345,
        "login": "test_user",
        "avatar_url": "https://example.com/avatar.png",
    }

    user = SimpleNamespace(
        id=user_id,
        github_username="test_user",
        email="test@example.com",
        avatar_url="https://example.com/avatar.png",
    )

    with (
        patch(
            "app.api.v1.endpoints.auth.GitHubOAuthService.exchange_code_with_metadata",
            new_callable=AsyncMock,
            return_value={
                "access_token": "github_test_token",
                "scope": "read:user user:email repo",
                "token_type": "bearer",
            },
        ),
        patch(
            "app.api.v1.endpoints.auth.GitHubOAuthService.get_github_user",
            new_callable=AsyncMock,
            return_value=github_profile,
        ),
        patch(
            "app.api.v1.endpoints.auth.GitHubOAuthService.get_primary_email",
            new_callable=AsyncMock,
            return_value="test@example.com",
        ),
        patch(
            "app.api.v1.endpoints.auth.UserService"
        ) as mock_user_service,
        patch(
            "app.api.v1.endpoints.auth.create_access_token",
            return_value="test.jwt.token",
        ),
        patch(
            "app.api.v1.endpoints.auth.GitHubOAuthConnectionService.save_connection",
        ) as mock_save_connection,
    ):
        mock_user_service.return_value.get_user_by_github_id.return_value = None
        mock_user_service.return_value.create_user.return_value = user

        response = client.get(
            "/api/v1/auth/callback",
            params={
                "code": "test_code",
                "state": state,
            },
        )

    assert response.status_code == 200

    data = response.json()

    assert data["message"] == "GitHub authentication successful."
    assert data["access_token"] == "test.jwt.token"
    assert data["token_type"] == "bearer"
    assert data["user"]["id"] == str(user_id)
    assert data["user"]["github_username"] == "test_user"

    mock_user_service.return_value.create_user.assert_called_once()

    mock_save_connection.assert_called_once_with(
        user_id=user_id,
        access_token="github_test_token",
        scopes="read:user user:email repo",
        token_type="bearer",
    )
