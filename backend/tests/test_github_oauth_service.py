from urllib.parse import parse_qs, urlparse

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import httpx
from app.core.config import get_settings
from app.services.github_oauth_service import GitHubOAuthService

import base64
import json

from pydantic import ValidationError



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


@pytest.mark.anyio
async def test_get_repository_pull_requests():
    pull_requests = [
        {
            "id": 12345,
            "number": 1,
            "title": "Add authentication",
            "state": "open",
            "head": {"sha": "head_sha_123"},
            "base": {"sha": "base_sha_123"},
            "merged_at": None,
        },
        {
            "id": 12346,
            "number": 2,
            "title": "Fix database issue",
            "state": "closed",
            "head": {"sha": "head_sha_456"},
            "base": {"sha": "base_sha_456"},
            "merged_at": "2026-12-20T10:00:00Z",
        },
    ]

    mock_response = MagicMock()
    mock_response.json.return_value = pull_requests
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_get = AsyncMock(return_value=mock_response)
        mock_client.return_value.__aenter__.return_value.get = mock_get

        result = await GitHubOAuthService.get_repository_pull_requests(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
        )

    assert len(result) == 2
    assert result[0]["title"] == "Add authentication"
    assert result[1]["merged_at"] is not None

    called_url = mock_get.await_args.args[0]
    assert called_url == (
        "https://api.github.com/repos/test-user/test-repo/pulls"
    )

    called_params = mock_get.await_args.kwargs["params"]
    assert called_params["state"] == "all"
    assert called_params["per_page"] == 100


@pytest.mark.anyio
async def test_get_repository_pull_requests_handles_pagination():
    first_page = [
        {
            "id": index,
            "number": index,
            "title": f"PR {index}",
            "state": "open",
            "head": {"sha": f"head-{index}"},
            "base": {"sha": f"base-{index}"},
        }
        for index in range(1, 101)
    ]

    second_page = [
        {
            "id": 101,
            "number": 101,
            "title": "PR 101",
            "state": "open",
            "head": {"sha": "head-101"},
            "base": {"sha": "base-101"},
        }
    ]

    mock_responses = []

    for pull_requests in [first_page, second_page]:
        mock_response = MagicMock()
        mock_response.json.return_value = pull_requests
        mock_response.raise_for_status.return_value = None
        mock_responses.append(mock_response)

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_get = AsyncMock(side_effect=mock_responses)
        mock_client.return_value.__aenter__.return_value.get = mock_get

        result = await GitHubOAuthService.get_repository_pull_requests(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
        )

    assert len(result) == 101
    assert mock_get.await_count == 2

    first_call_params = mock_get.await_args_list[0].kwargs["params"]
    second_call_params = mock_get.await_args_list[1].kwargs["params"]

    assert first_call_params["page"] == 1
    assert second_call_params["page"] == 2


@pytest.mark.anyio
async def test_get_repository_pull_requests_rejects_invalid_response():
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "message": "Not Found"
    }
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=mock_response
        )

        with pytest.raises(
            ValueError,
            match="GitHub returned an invalid pull request response.",
        ):
            await GitHubOAuthService.get_repository_pull_requests(
                access_token="test_token",
                owner="test-user",
                repo="test-repo",
            )


@pytest.mark.anyio
async def test_get_pull_request():
    expected_head_sha = "a" * 40
    expected_base_sha = "b" * 40

    mock_response = MagicMock()
    mock_response.json.return_value = {
        "number": 12,
        "head": {"sha": expected_head_sha},
        "base": {"sha": expected_base_sha},
    }
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_get = AsyncMock(return_value=mock_response)
        mock_client.return_value.__aenter__.return_value.get = mock_get

        result = await GitHubOAuthService.get_pull_request(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            pull_number=12,
        )

    assert result == {
        "head_sha": expected_head_sha,
        "base_sha": expected_base_sha,
    }

    called_url = mock_get.await_args.args[0]

    assert called_url == (
        "https://api.github.com/repos/test-user/test-repo/pulls/12"
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "pull_number",
    [0, -1, True, "12"],
)
async def test_get_pull_request_rejects_invalid_pull_number(
    pull_number,
):
    with pytest.raises(
        ValueError,
        match="Pull request number must be positive.",
    ):
        await GitHubOAuthService.get_pull_request(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            pull_number=pull_number,
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("owner", "repo"),
    [
        ("", "test-repo"),
        ("test-user", ""),
        (" ", "test-repo"),
        ("test-user", " "),
    ],
)
async def test_get_pull_request_rejects_missing_repository_details(
    owner,
    repo,
):
    with pytest.raises(ValueError):
        await GitHubOAuthService.get_pull_request(
            access_token="test_token",
            owner=owner,
            repo=repo,
            pull_number=12,
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "response_data",
    [
        {"message": "Not Found"},
        {"head": None, "base": {"sha": "b" * 40}},
        {"head": {"sha": "invalid"}, "base": {"sha": "b" * 40}},
        {"head": {"sha": "a" * 40}, "base": {"sha": "invalid"}},
    ],
)
async def test_get_pull_request_rejects_invalid_response(
    response_data,
):
    mock_response = MagicMock()
    mock_response.json.return_value = response_data
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=mock_response
        )

        with pytest.raises(ValueError):
            await GitHubOAuthService.get_pull_request(
                access_token="test_token",
                owner="test-user",
                repo="test-repo",
                pull_number=12,
            )


@pytest.mark.anyio
async def test_get_pull_request_files():
    files = [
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
    ]

    mock_response = MagicMock()
    mock_response.json.return_value = files
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_get = AsyncMock(return_value=mock_response)
        mock_client.return_value.__aenter__.return_value.get = mock_get

        result = await GitHubOAuthService.get_pull_request_files(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            pull_number=12,
        )

    assert len(result) == 2
    assert result[0]["filename"] == "app/auth.py"
    assert result[0]["additions"] == 10
    assert result[1]["status"] == "added"

    called_url = mock_get.await_args.args[0]

    assert called_url == (
        "https://api.github.com/repos/test-user/test-repo/pulls/12/files"
    )

    assert mock_get.await_args.kwargs["params"] == {
        "per_page": 100,
        "page": 1,
    }


@pytest.mark.anyio
async def test_get_pull_request_files_handles_pagination():
    first_page = [
        {
            "filename": f"app/file_{index}.py",
            "status": "modified",
            "additions": 1,
            "deletions": 0,
        }
        for index in range(100)
    ]

    second_page = [
        {
            "filename": "app/final_file.py",
            "status": "added",
            "additions": 5,
            "deletions": 0,
        }
    ]

    mock_responses = []

    for page_files in [first_page, second_page]:
        mock_response = MagicMock()
        mock_response.json.return_value = page_files
        mock_response.raise_for_status.return_value = None
        mock_responses.append(mock_response)

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_get = AsyncMock(side_effect=mock_responses)
        mock_client.return_value.__aenter__.return_value.get = mock_get

        result = await GitHubOAuthService.get_pull_request_files(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            pull_number=12,
        )

    assert len(result) == 101
    assert mock_get.await_count == 2

    first_call_params = mock_get.await_args_list[0].kwargs["params"]
    second_call_params = mock_get.await_args_list[1].kwargs["params"]

    assert first_call_params["page"] == 1
    assert second_call_params["page"] == 2


@pytest.mark.anyio
async def test_get_pull_request_files_rejects_invalid_response():
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "message": "Not Found"
    }
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.get = AsyncMock(
            return_value=mock_response
        )

        with pytest.raises(
            ValueError,
            match="GitHub returned an invalid pull request files response.",
        ):
            await GitHubOAuthService.get_pull_request_files(
                access_token="test_token",
                owner="test-user",
                repo="test-repo",
                pull_number=12,
            )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "pull_number",
    [0, -1, True, "12"],
)
async def test_get_pull_request_files_rejects_invalid_pull_number(
    pull_number,
):
    with pytest.raises(
        ValueError,
        match="Pull request number must be positive.",
    ):
        await GitHubOAuthService.get_pull_request_files(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            pull_number=pull_number,
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("owner", "repo"),
    [
        ("", "test-repo"),
        ("test-user", ""),
        (" ", "test-repo"),
        ("test-user", " "),
    ],
)
async def test_get_pull_request_files_rejects_missing_repository_details(
    owner,
    repo,
):
    with pytest.raises(ValueError):
        await GitHubOAuthService.get_pull_request_files(
            access_token="test_token",
            owner=owner,
            repo=repo,
            pull_number=12,
        )


@pytest.mark.anyio
async def test_get_repository_git_tree():
    expected_tree = {
        "sha": "a" * 40,
        "truncated": False,
        "tree": [
            {
                "path": "app/main.py",
                "mode": "100644",
                "type": "blob",
                "sha": "b" * 40,
                "size": 100,
            }
        ],
    }

    mock_response = MagicMock()
    mock_response.aiter_bytes = MagicMock(
        return_value=iter([__import__("json").dumps(expected_tree).encode()])
    )

    async def mock_stream():
        yield __import__("json").dumps(expected_tree).encode()

    mock_response.aiter_bytes = mock_stream
    mock_response.__aenter__ = AsyncMock(return_value=mock_response)
    mock_response.__aexit__ = AsyncMock(return_value=None)
    mock_response.raise_for_status = MagicMock(return_value=None)

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_instance = mock_client.return_value
        mock_instance.__aenter__.return_value.stream = MagicMock(
            return_value=mock_response
        )

        result = await GitHubOAuthService.get_repository_git_tree(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            tree_sha="a" * 40,
        )

    assert result == expected_tree


@pytest.mark.anyio
@pytest.mark.parametrize(
    "tree_sha",
    ["", "invalid", "a" * 39, "a" * 41, "g" * 40],
)
async def test_get_repository_git_tree_rejects_invalid_sha(tree_sha):
    with pytest.raises(ValueError, match="Invalid Git tree SHA"):
        await GitHubOAuthService.get_repository_git_tree(
            "test_token",
            "test-user",
            "test-repo",
            tree_sha,
        )


@pytest.mark.anyio
async def test_get_repository_git_tree_rejects_truncated_tree():
    import json

    tree = {
        "truncated": True,
        "tree": [],
    }

    async def mock_stream():
        yield json.dumps(tree).encode()

    mock_response = MagicMock()
    mock_response.aiter_bytes = mock_stream
    mock_response.__aenter__ = AsyncMock(return_value=mock_response)
    mock_response.__aexit__ = AsyncMock(return_value=None)
    mock_response.raise_for_status = MagicMock(return_value=None)

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.stream = MagicMock(
            return_value=mock_response
        )

        with pytest.raises(ValueError, match="truncated"):
            await GitHubOAuthService.get_repository_git_tree(
                "test_token",
                "test-user",
                "test-repo",
                "a" * 40,
            )



def create_mock_blob_response(content: bytes):
    async def mock_aiter_bytes():
        yield content

    response = MagicMock()
    response.aiter_bytes = mock_aiter_bytes
    response.__aenter__ = AsyncMock(return_value=response)
    response.__aexit__ = AsyncMock(return_value=None)
    response.raise_for_status = MagicMock(return_value=None)

    return response


@pytest.mark.anyio
async def test_get_git_blob():
    source_code = "def hello():\n    return 'Hello World'\n"
    encoded = base64.b64encode(source_code.encode()).decode()

    response_data = {
        "sha": "a" * 40,
        "encoding": "base64",
        "size": len(source_code.encode()),
        "content": encoded,
    }

    mock_response = create_mock_blob_response(
        json.dumps(response_data).encode()
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.stream = MagicMock(
            return_value=mock_response
        )

        result = await GitHubOAuthService.get_git_blob(
            "test_token",
            "test-user",
            "test-repo",
            "a" * 40,
        )

    assert result == source_code


@pytest.mark.anyio
@pytest.mark.parametrize(
    "blob_sha",
    ["", "invalid", "a" * 39, "a" * 41, "g" * 40],
)
async def test_get_git_blob_rejects_invalid_sha(blob_sha):
    with pytest.raises(ValueError, match="Invalid Git blob SHA"):
        await GitHubOAuthService.get_git_blob(
            "test_token",
            "test-user",
            "test-repo",
            blob_sha,
        )


@pytest.mark.anyio
async def test_get_git_blob_rejects_unsupported_encoding():
    response_data = {
        "encoding": "utf-8",
        "content": "hello",
    }

    mock_response = create_mock_blob_response(
        json.dumps(response_data).encode()
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.stream = MagicMock(
            return_value=mock_response
        )

        with pytest.raises(ValueError, match="unsupported blob encoding"):
            await GitHubOAuthService.get_git_blob(
                "test_token", "test-user", "test-repo", "a" * 40
            )

@pytest.mark.anyio
async def test_get_git_blob_rejects_mismatched_sha():
    response_data = {
        "sha": "b" * 40,
        "size": 5,
        "encoding": "base64",
        "content": base64.b64encode(b"hello").decode(),
    }

    mock_response = create_mock_blob_response(
        json.dumps(response_data).encode()
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.stream = MagicMock(
            return_value=mock_response
        )

        with pytest.raises(ValueError, match="mismatched Git blob SHA"):
            await GitHubOAuthService.get_git_blob(
                "test_token", "test-user", "test-repo", "a" * 40
            )

@pytest.mark.anyio
@pytest.mark.parametrize(
    "declared_size",
    [None, -1, True, "5"],
)
async def test_get_git_blob_rejects_invalid_declared_size(declared_size):
    response_data = {
        "sha": "a" * 40,
        "size": declared_size,
        "encoding": "base64",
        "content": base64.b64encode(b"hello").decode(),
    }

    mock_response = create_mock_blob_response(
        json.dumps(response_data).encode()
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.stream = MagicMock(
            return_value=mock_response
        )

        with pytest.raises(ValueError, match="invalid Git blob size"):
            await GitHubOAuthService.get_git_blob(
                "test_token", "test-user", "test-repo", "a" * 40
            )

@pytest.mark.anyio
async def test_get_git_blob_rejects_declared_size_mismatch():
    response_data = {
        "sha": "a" * 40,
        "size": 10,
        "encoding": "base64",
        "content": base64.b64encode(b"hello").decode(),
    }

    mock_response = create_mock_blob_response(
        json.dumps(response_data).encode()
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.stream = MagicMock(
            return_value=mock_response
        )

        with pytest.raises(
            ValueError,
            match="size does not match its metadata",
        ):
            await GitHubOAuthService.get_git_blob(
                "test_token", "test-user", "test-repo", "a" * 40
            )


@pytest.mark.anyio
async def test_get_git_blob_rejects_invalid_base64():
    response_data = {
        "sha": "a" * 40,
        "size": 10,
        "encoding": "base64",
        "content": "%%%invalid-base64%%%",
    }

    mock_response = create_mock_blob_response(
        json.dumps(response_data).encode()
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.stream = MagicMock(
            return_value=mock_response
        )

        with pytest.raises(ValueError, match="invalid Base64"):
            await GitHubOAuthService.get_git_blob(
                "test_token", "test-user", "test-repo", "a" * 40
            )


@pytest.mark.anyio
async def test_get_git_blob_rejects_binary_content():
    response_data = {
        "sha": "a" * 40,
        "size": 2,
        "encoding": "base64",
        "content": base64.b64encode(b"\xff\xfe").decode(),
    }

    mock_response = create_mock_blob_response(
        json.dumps(response_data).encode()
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.stream = MagicMock(
            return_value=mock_response
        )

        with pytest.raises(ValueError, match="not valid UTF-8"):
            await GitHubOAuthService.get_git_blob(
                "test_token", "test-user", "test-repo", "a" * 40
            )


@pytest.mark.anyio
async def test_get_git_blob_rejects_oversized_content(monkeypatch):
    monkeypatch.setattr(
        GitHubOAuthService,
        "MAX_GIT_BLOB_CONTENT_BYTES",
        3,
    )

    response_data = {
        "sha": "a" * 40,
        "size": 3,
        "encoding": "base64",
        "content": base64.b64encode(b"four").decode(),
    }

    mock_response = create_mock_blob_response(
        json.dumps(response_data).encode()
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.stream = MagicMock(
            return_value=mock_response
        )

        with pytest.raises(ValueError, match="exceeds the allowed file size"):
            await GitHubOAuthService.get_git_blob(
                "test_token", "test-user", "test-repo", "a" * 40
            )


@pytest.mark.anyio
async def test_get_git_blob_rejects_oversized_response(monkeypatch):
    monkeypatch.setattr(
        GitHubOAuthService,
        "MAX_GIT_BLOB_RESPONSE_BYTES",
        10,
    )

    mock_response = create_mock_blob_response(b"x" * 11)

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.stream = MagicMock(
            return_value=mock_response
        )

        with pytest.raises(ValueError, match="response exceeds the allowed size"):
            await GitHubOAuthService.get_git_blob(
                "test_token", "test-user", "test-repo", "a" * 40
            )


@pytest.mark.anyio
async def test_create_pull_request_review():
    review_payload = {
        "commit_id": "a" * 40,
        "body": "Automated CodeGuardian review.",
        "event": "COMMENT",
        "comments": [
            {
                "path": "app/auth.py",
                "body": "Potential authentication bug.",
                "line": 12,
                "side": "RIGHT",
            }
        ],
    }

    response_data = {
        "id": 12345,
        "html_url": "https://github.com/test-user/test-repo/pull/1#pullrequestreview-12345",
        "state": "COMMENTED",
    }

    mock_response = MagicMock()
    mock_response.json.return_value = response_data
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=mock_response
        )

        result = await GitHubOAuthService.create_pull_request_review(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            pull_number=1,
            review=review_payload,
        )

        mock_client.return_value.__aenter__.return_value.post.assert_awaited_once()

        call_args = (
            mock_client.return_value.__aenter__.return_value.post.call_args
        )

        assert call_args.args[0] == (
            "https://api.github.com/repos/test-user/test-repo/"
            "pulls/1/reviews"
        )

        assert call_args.kwargs["headers"]["Authorization"] == (
            "Bearer test_token"
        )

        assert call_args.kwargs["json"] == review_payload

    assert result == {
        "id": 12345,
        "html_url": response_data["html_url"],
        "state": "COMMENTED",
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    "pull_number",
    [0, -1, True, "1"],
)
async def test_create_pull_request_review_rejects_invalid_pull_number(
    pull_number,
):
    with pytest.raises(
        ValueError,
        match="Pull request number must be positive",
    ):
        await GitHubOAuthService.create_pull_request_review(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            pull_number=pull_number,
            review={
                "commit_id": "a" * 40,
                "body": "Review",
            },
        )


@pytest.mark.anyio
async def test_create_pull_request_review_rejects_missing_repository_details():
    with pytest.raises(ValueError, match="Repository owner is required"):
        await GitHubOAuthService.create_pull_request_review(
            access_token="test_token",
            owner=" ",
            repo="test-repo",
            pull_number=1,
            review={},
        )

    with pytest.raises(ValueError, match="Repository name is required"):
        await GitHubOAuthService.create_pull_request_review(
            access_token="test_token",
            owner="test-user",
            repo=" ",
            pull_number=1,
            review={},
        )


@pytest.mark.anyio
async def test_create_pull_request_review_rejects_invalid_payload():
    with pytest.raises(ValueError, match="Review payload must be an object"):
        await GitHubOAuthService.create_pull_request_review(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            pull_number=1,
            review=[],
        )

    with pytest.raises(ValidationError):
        await GitHubOAuthService.create_pull_request_review(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            pull_number=1,
            review={
                "commit_id": "invalid",
                "body": "Review",
            },
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "response_data",
    [
        [],
        {"id": 0, "html_url": "https://github.com/test/repo/pull/1"},
        {"id": 123, "html_url": "http://github.com/test/repo/pull/1"},
        {"id": 123, "html_url": "https://example.com/review"},
    ],
)
async def test_create_pull_request_review_rejects_invalid_response(
    response_data,
):
    mock_response = MagicMock()
    mock_response.json.return_value = response_data
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=mock_response
        )

        with pytest.raises(
            ValueError,
            match="invalid review response|invalid review metadata",
        ):
            await GitHubOAuthService.create_pull_request_review(
                access_token="test_token",
                owner="test-user",
                repo="test-repo",
                pull_number=1,
                review={
                    "commit_id": "a" * 40,
                    "body": "Review",
                },
            )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "status_code",
    [401, 403, 404, 422, 429, 500],
)
async def test_create_pull_request_review_propagates_github_http_errors(
    status_code,
):
    request = httpx.Request(
        "POST",
        "https://api.github.com/repos/test-user/test-repo/pulls/1/reviews",
    )

    response = httpx.Response(
        status_code=status_code,
        request=request,
    )

    mock_response = MagicMock()
    mock_response.raise_for_status.side_effect = (
        httpx.HTTPStatusError(
            f"HTTP {status_code}",
            request=request,
            response=response,
        )
    )

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=mock_response
        )

        with pytest.raises(httpx.HTTPStatusError):
            await GitHubOAuthService.create_pull_request_review(
                access_token="test_token",
                owner="test-user",
                repo="test-repo",
                pull_number=1,
                review={
                    "commit_id": "a" * 40,
                    "body": "Review",
                },
            )


@pytest.mark.anyio
async def test_create_pull_request_review_rejects_invalid_state():
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "id": 12345,
        "html_url": "https://github.com/test-user/test-repo/pull/1",
        "state": "unknown",
    }
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_client.return_value.__aenter__.return_value.post = AsyncMock(
            return_value=mock_response
        )

        with pytest.raises(
            ValueError,
            match="invalid review metadata",
        ):
            await GitHubOAuthService.create_pull_request_review(
                access_token="test_token",
                owner="test-user",
                repo="test-repo",
                pull_number=1,
                review={
                    "commit_id": "a" * 40,
                    "body": "Review",
                },
            )


@pytest.mark.anyio
async def test_create_pull_request_comment():
    body = "CodeGuardian AI test execution report."

    mock_response = MagicMock()
    mock_response.json.return_value = {
        "id": 12345,
        "html_url": "https://github.com/test-user/test-repo/pull/1#issuecomment-12345",
    }
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_instance = mock_client.return_value.__aenter__.return_value
        mock_instance.post = AsyncMock(return_value=mock_response)

        result = await GitHubOAuthService.create_pull_request_comment(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            issue_number=1,
            body=body,
        )

    assert result == {
        "id": 12345,
        "html_url": "https://github.com/test-user/test-repo/pull/1#issuecomment-12345",
    }

    mock_instance.post.assert_awaited_once()

    args, kwargs = mock_instance.post.call_args

    assert args[0] == (
        "https://api.github.com/repos/test-user/test-repo/issues/1/comments"
    )
    assert kwargs["json"] == {"body": body}
    assert kwargs["headers"]["Authorization"] == "Bearer test_token"


@pytest.mark.anyio
async def test_update_pull_request_comment():
    body = "Updated CodeGuardian AI test report."

    mock_response = MagicMock()
    mock_response.json.return_value = {
        "id": 12345,
        "html_url": "https://github.com/test-user/test-repo/pull/1#issuecomment-12345",
    }
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_instance = mock_client.return_value.__aenter__.return_value
        mock_instance.patch = AsyncMock(return_value=mock_response)

        result = await GitHubOAuthService.update_pull_request_comment(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            comment_id=12345,
            body=body,
        )

    assert result == {
        "id": 12345,
        "html_url": "https://github.com/test-user/test-repo/pull/1#issuecomment-12345",
    }

    mock_instance.patch.assert_awaited_once()

    args, kwargs = mock_instance.patch.call_args

    assert args[0] == (
        "https://api.github.com/repos/test-user/test-repo/issues/comments/12345"
    )
    assert kwargs["json"] == {"body": body}
    assert kwargs["headers"]["Authorization"] == "Bearer test_token"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "kwargs, expected_error",
    [
        ({"owner": "", "repo": "test-repo", "issue_number": 1, "body": "Report"}, "Repository owner is required."),
        ({"owner": "test-user", "repo": "", "issue_number": 1, "body": "Report"}, "Repository name is required."),
        ({"owner": "test-user", "repo": "test-repo", "issue_number": 0, "body": "Report"}, "Issue number must be positive."),
        ({"owner": "test-user", "repo": "test-repo", "issue_number": True, "body": "Report"}, "Issue number must be positive."),
        ({"owner": "test-user", "repo": "test-repo", "issue_number": 1, "body": " "}, "Comment body is required."),
    ],
)
async def test_create_pull_request_comment_rejects_invalid_arguments(
    kwargs,
    expected_error,
):
    with pytest.raises(ValueError, match=expected_error):
        await GitHubOAuthService.create_pull_request_comment(
            access_token="test_token",
            **kwargs,
        )


@pytest.mark.anyio
@pytest.mark.parametrize(
    "kwargs, expected_error",
    [
        ({"owner": "", "repo": "test-repo", "comment_id": 123, "body": "Report"}, "Repository owner is required."),
        ({"owner": "test-user", "repo": "", "comment_id": 123, "body": "Report"}, "Repository name is required."),
        ({"owner": "test-user", "repo": "test-repo", "comment_id": 0, "body": "Report"}, "Comment ID must be positive."),
        ({"owner": "test-user", "repo": "test-repo", "comment_id": True, "body": "Report"}, "Comment ID must be positive."),
        ({"owner": "test-user", "repo": "test-repo", "comment_id": 123, "body": " "}, "Comment body is required."),
    ],
)
async def test_update_pull_request_comment_rejects_invalid_arguments(
    kwargs,
    expected_error,
):
    with pytest.raises(ValueError, match=expected_error):
        await GitHubOAuthService.update_pull_request_comment(
            access_token="test_token",
            **kwargs,
        )


@pytest.mark.anyio
async def test_create_pull_request_comment_rejects_invalid_response():
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "id": "invalid",
        "html_url": "https://github.com/test-user/test-repo/pull/1",
    }
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_instance = mock_client.return_value.__aenter__.return_value
        mock_instance.post = AsyncMock(return_value=mock_response)

        with pytest.raises(ValueError, match="invalid comment metadata"):
            await GitHubOAuthService.create_pull_request_comment(
                access_token="test_token",
                owner="test-user",
                repo="test-repo",
                issue_number=1,
                body="Report",
            )


@pytest.mark.anyio
async def test_update_pull_request_comment_rejects_mismatched_response_id():
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "id": 99999,
        "html_url": "https://github.com/test-user/test-repo/pull/1",
    }
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_instance = mock_client.return_value.__aenter__.return_value
        mock_instance.patch = AsyncMock(return_value=mock_response)

        with pytest.raises(ValueError, match="invalid comment metadata"):
            await GitHubOAuthService.update_pull_request_comment(
                access_token="test_token",
                owner="test-user",
                repo="test-repo",
                comment_id=12345,
                body="Updated report",
            )


@pytest.mark.anyio
async def test_create_commit_status_successfully_publishes_status():
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "id": 12345,
        "state": "success",
        "context": "codeguardian/ai-review",
        "url": "https://api.github.com/repos/test-user/test-repo/statuses/12345",
    }
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_instance = mock_client.return_value.__aenter__.return_value
        mock_instance.post = AsyncMock(return_value=mock_response)

        result = await GitHubOAuthService.create_commit_status(
            access_token="test_token",
            owner="test-user",
            repo="test-repo",
            sha="a" * 40,
            state="success",
            description="AI review completed successfully",
        )

    assert result["id"] == 12345
    assert result["state"] == "success"
    assert result["context"] == "codeguardian/ai-review"

    args, kwargs = mock_instance.post.call_args

    assert args[0] == (
        "https://api.github.com/repos/test-user/test-repo/statuses/"
        + ("a" * 40)
    )
    assert kwargs["json"] == {
        "state": "success",
        "description": "AI review completed successfully",
        "context": "codeguardian/ai-review",
    }
    assert kwargs["headers"]["Authorization"] == "Bearer test_token"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "kwargs, expected_error",
    [
        ({"owner": "", "repo": "test-repo", "sha": "a" * 40, "state": "success", "description": "Review completed"}, "Repository owner is required."),
        ({"owner": "test-user", "repo": "", "sha": "a" * 40, "state": "success", "description": "Review completed"}, "Repository name is required."),
        ({"owner": "test-user", "repo": "test-repo", "sha": "invalid", "state": "success", "description": "Review completed"}, "Invalid commit SHA."),
        ({"owner": "test-user", "repo": "test-repo", "sha": "a" * 40, "state": "invalid", "description": "Review completed"}, "Invalid commit status state."),
        ({"owner": "test-user", "repo": "test-repo", "sha": "a" * 40, "state": "success", "description": " "}, "Invalid commit status description."),
        ({"owner": "test-user", "repo": "test-repo", "sha": "a" * 40, "state": "success", "description": "x" * 141}, "Invalid commit status description."),
        ({"owner": "test-user", "repo": "test-repo", "sha": "a" * 40, "state": "success", "description": "Review completed", "context": " "}, "Invalid commit status context."),
        ({"owner": "test-user", "repo": "test-repo", "sha": "a" * 40, "state": "success", "description": "Review completed", "context": "x" * 101}, "Invalid commit status context."),
        ({"owner": "test-user", "repo": "test-repo", "sha": "a" * 40, "state": "success", "description": "Review completed", "target_url": "http://example.com"}, "Target URL must use HTTPS."),
    ],
)
async def test_create_commit_status_rejects_invalid_arguments(
    kwargs,
    expected_error,
):
    with pytest.raises(ValueError, match=expected_error):
        await GitHubOAuthService.create_commit_status(
            access_token="test_token",
            **kwargs,
        )


@pytest.mark.anyio
async def test_create_commit_status_rejects_invalid_response():
    mock_response = MagicMock()
    mock_response.json.return_value = {
        "id": "invalid",
        "state": "success",
        "context": "codeguardian/ai-review",
        "url": "https://api.github.com/repos/test-user/test-repo/statuses/12345",
    }
    mock_response.raise_for_status.return_value = None

    with patch(
        "app.services.github_oauth_service.httpx.AsyncClient"
    ) as mock_client:
        mock_instance = mock_client.return_value.__aenter__.return_value
        mock_instance.post = AsyncMock(return_value=mock_response)

        with pytest.raises(ValueError, match="invalid commit status metadata"):
            await GitHubOAuthService.create_commit_status(
                access_token="test_token",
                owner="test-user",
                repo="test-repo",
                sha="a" * 40,
                state="success",
                description="Review completed",
            )