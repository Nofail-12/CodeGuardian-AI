
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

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


def test_protected_endpoint_rejects_missing_token(client):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Invalid or missing authentication token."
    )


def test_protected_endpoint_rejects_invalid_token(client):
    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": "Bearer invalid.token.value"
        },
    )

    assert response.status_code == 401


def test_protected_endpoint_rejects_expired_token(client):
    with patch(
        "app.api.dependencies.verify_access_token",
        return_value=None,
    ):
        response = client.get(
            "/api/v1/auth/me",
            headers={
                "Authorization": "Bearer expired.test.token"
            },
        )

    assert response.status_code == 401


def test_protected_endpoint_rejects_nonexistent_user(client):
    user_id = uuid4()

    with patch(
        "app.api.dependencies.verify_access_token",
        return_value=user_id,
    ), patch(
        "app.api.dependencies.UserService"
    ) as mock_user_service:

        mock_user_service.return_value.get_user.return_value = None

        response = client.get(
            "/api/v1/auth/me",
            headers={
                "Authorization": "Bearer valid.test.token"
            },
        )

    assert response.status_code == 401


def test_protected_endpoint_returns_authenticated_user(client):
    user_id = uuid4()

    user = SimpleNamespace(
        id=user_id,
        github_username="test_user",
        email="test@example.com",
        avatar_url="https://example.com/avatar.png",
    )

    with patch(
        "app.api.dependencies.verify_access_token",
        return_value=user_id,
    ), patch(
        "app.api.dependencies.UserService"
    ) as mock_user_service:

        mock_user_service.return_value.get_user.return_value = user

        response = client.get(
            "/api/v1/auth/me",
            headers={
                "Authorization": "Bearer valid.test.token"
            },
        )

    assert response.status_code == 200

    assert response.json() == {
        "id": str(user_id),
        "github_username": "test_user",
        "email": "test@example.com",
        "avatar_url": "https://example.com/avatar.png",
    }


def test_protected_endpoint_accepts_valid_access_token_cookie(client):
    user_id = uuid4()

    user = SimpleNamespace(
        id=user_id,
        github_username="test_user",
        email="test@example.com",
        avatar_url="https://example.com/avatar.png",
    )

    with patch(
        "app.api.dependencies.verify_access_token",
        return_value=user_id,
    ), patch(
        "app.api.dependencies.UserService"
    ) as mock_user_service:

        mock_user_service.return_value.get_user.return_value = user

        client.cookies.set("access_token", "valid.test.token")

        response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert response.json()["id"] == str(user_id)


def test_protected_endpoint_rejects_invalid_access_token_cookie(client):
    with patch(
        "app.api.dependencies.verify_access_token",
        return_value=None,
    ):
        client.cookies.set("access_token", "invalid.test.token")

        response = client.get("/api/v1/auth/me")

    assert response.status_code == 401

def test_cookie_request_accepts_trusted_origin(client):
    user_id = uuid4()

    user = SimpleNamespace(
        id=user_id,
        github_username="test_user",
        email="test@example.com",
        avatar_url=None,
    )

    with patch(
        "app.api.dependencies.verify_access_token",
        return_value=user_id,
    ), patch(
        "app.api.dependencies.UserService"
    ) as mock_user_service:

        mock_user_service.return_value.get_user.return_value = user

        client.cookies.set("access_token", "valid.test.token")

        response = client.post(
            "/api/v1/auth/logout",
            headers={"Origin": "http://127.0.0.1:3000"},
        )

    assert response.status_code == 200


def test_cookie_request_rejects_untrusted_origin(client):
    user_id = uuid4()

    user = SimpleNamespace(
        id=user_id,
        github_username="test_user",
        email="test@example.com",
        avatar_url=None,
    )

    with patch(
        "app.api.dependencies.verify_access_token",
        return_value=user_id,
    ), patch(
        "app.api.dependencies.UserService"
    ) as mock_user_service:

        mock_user_service.return_value.get_user.return_value = user

        client.cookies.set("access_token", "valid.test.token")

        response = client.post(
            "/api/v1/auth/logout",
            headers={"Origin": "http://malicious.example"},
        )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Invalid or missing request origin."
    )


def test_cookie_request_rejects_missing_origin(client):
    user_id = uuid4()

    user = SimpleNamespace(
        id=user_id,
        github_username="test_user",
        email="test@example.com",
        avatar_url=None,
    )

    with patch(
        "app.api.dependencies.verify_access_token",
        return_value=user_id,
    ), patch(
        "app.api.dependencies.UserService"
    ) as mock_user_service:

        mock_user_service.return_value.get_user.return_value = user

        client.cookies.set("access_token", "valid.test.token")

        response = client.post("/api/v1/auth/logout")

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "Invalid or missing request origin."
    )