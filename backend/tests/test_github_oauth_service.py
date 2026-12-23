from urllib.parse import parse_qs, urlparse

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import httpx
from app.core.config import get_settings
from app.services.github_oauth_service import GitHubOAuthService


def test_generate_state():
    state = GitHubOAuthService.generate_state()

    assert isinstance(state, str)
    assert len(state) > 20


def test_generate_unique_states():
    first_state = GitHubOAuthService.generate_state()
    second_state = GitHubOAuthService.generate_state()

    assert first_state != second_state


def test_verify_valid_state():
    state = GitHubOAuthService.generate_state()

    assert GitHubOAuthService.verify_state(state, state) is True


def test_verify_invalid_state():
    assert GitHubOAuthService.verify_state(
        "received-state",
        "different-state",
    ) is False


def test_verify_missing_state():
    assert GitHubOAuthService.verify_state(
        "",
        "stored-state",
    ) is False

    assert GitHubOAuthService.verify_state(
        "received-state",
        None,
    ) is False


def test_get_authorization_url():
    settings = get_settings()
    state = GitHubOAuthService.generate_state()

    url = GitHubOAuthService.get_authorization_url(state)

    parsed_url = urlparse(url)
    params = parse_qs(parsed_url.query)

    assert parsed_url.scheme == "https"
    assert parsed_url.netloc == "github.com"
    assert parsed_url.path == "/login/oauth/authorize"

    assert params["client_id"] == [settings.GITHUB_CLIENT_ID]
    assert params["redirect_uri"] == [settings.GITHUB_REDIRECT_URI]
    assert params["scope"] == ["read:user user:email repo"]
    assert params["state"] == [state]

@pytest.mark.anyio
async def test_exchange_code():
    mock_response = httpx.Response(
        200,
        json={"access_token": "test_access_token"},
        request=httpx.Request("POST", "https://github.com/login/oauth/access_token"),
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_instance = mock_client.return_value.__aenter__.return_value
        mock_instance.post = AsyncMock(return_value=mock_response)

        result = await GitHubOAuthService.exchange_code("test_code")

    assert result == "test_access_token"


@pytest.mark.anyio
async def test_get_github_user():
    expected_user = {
        "id": 12345,
        "login": "test_user",
        "avatar_url": "https://example.com/avatar.png",
    }

    mock_response = httpx.Response(
        200,
        json=expected_user,
        request=httpx.Request("GET", "https://api.github.com/user"),
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_instance = mock_client.return_value.__aenter__.return_value
        mock_instance.get = AsyncMock(return_value=mock_response)

        result = await GitHubOAuthService.get_github_user("test_token")

    assert result == expected_user


@pytest.mark.anyio
async def test_get_primary_email():
    expected_emails = [
        {
            "email": "secondary@example.com",
            "primary": False,
            "verified": True,
        },
        {
            "email": "primary@example.com",
            "primary": True,
            "verified": True,
        },
    ]

    mock_response = httpx.Response(
        200,
        json=expected_emails,
        request=httpx.Request("GET", "https://api.github.com/user/emails"),
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_instance = mock_client.return_value.__aenter__.return_value
        mock_instance.get = AsyncMock(return_value=mock_response)

        result = await GitHubOAuthService.get_primary_email("test_token")

    assert result == "primary@example.com"


@pytest.mark.anyio
async def test_get_user_repositories():
    repositories = [
        {
            "id": 123,
            "full_name": "test-user/public-repo",
            "private": False,
        },
        {
            "id": 456,
            "full_name": "test-user/private-repo",
            "private": True,
        },
    ]

    mock_response = MagicMock()
    mock_response.json.return_value = repositories
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=mock_response
        )

        result = await GitHubOAuthService.get_user_repositories(
            "test_token"
        )

    assert len(result) == 2
    assert result[0]["private"] is False
    assert result[1]["private"] is True

@pytest.mark.anyio
async def test_get_user_repositories_handles_pagination():
    first_page = [
        {
            "id": index,
            "full_name": f"test-user/repo-{index}",
            "private": False,
        }
        for index in range(100)
    ]

    second_page = [
        {
            "id": 101,
            "full_name": "test-user/repo-101",
            "private": True,
        }
    ]

    mock_responses = []

    for repositories in [first_page, second_page]:
        mock_response = MagicMock()
        mock_response.json.return_value = repositories
        mock_response.raise_for_status.return_value = None
        mock_responses.append(mock_response)

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_get = AsyncMock(side_effect=mock_responses)

        mock_client.return_value.__aenter__.return_value.get = mock_get

        result = await GitHubOAuthService.get_user_repositories(
            "test_token"
        )

    assert len(result) == 101
    assert mock_get.await_count == 2
    assert result[-1]["private"] is True