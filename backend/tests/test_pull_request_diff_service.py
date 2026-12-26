
from uuid import uuid4
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.user import User
from app.models.github_oauth_connection import GitHubOAuthConnection
from app.models.repository import Repository
from app.models.pull_request import PullRequest
from app.services.pull_request_diff_service import PullRequestDiffService


@pytest.fixture
def db():
    connection = engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture
def setup_pull_request(db):
    user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"diff_user_{uuid4().hex[:8]}",
    )
    db.add(user)
    db.flush()

    connection = GitHubOAuthConnection(
        user_id=user.id,
        encrypted_access_token="encrypted_test_token",
    )
    db.add(connection)
    db.flush()

    repository = Repository(
        github_repo_id=uuid4().int % 1_000_000_000 + 1,
        full_name="test-user/test-repo",
        default_branch="main",
        is_private=False,
        github_oauth_connection_id=connection.id,
    )
    db.add(repository)
    db.flush()

    pull_request = PullRequest(
        github_pr_id=uuid4().int % 1_000_000_000 + 1,
        pr_number=12,
        title="Add authentication",
        state="open",
        head_sha="head_sha_123",
        base_sha="base_sha_123",
        repository_id=repository.id,
    )
    db.add(pull_request)
    db.flush()

    return user, connection, repository, pull_request


@pytest.mark.anyio
async def test_get_pull_request_diff_success(
    db,
    setup_pull_request,
):
    user, connection, repository, pull_request = setup_pull_request

    github_files = [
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

    live_metadata = {
        "head_sha": "a" * 40,
        "base_sha": "b" * 40,
    }

    with (
        patch(
            "app.services.pull_request_diff_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.pull_request_diff_service.GitHubOAuthService.get_pull_request",
            new_callable=AsyncMock,
            side_effect=[live_metadata, live_metadata],
        ) as mock_metadata,
        patch(
            "app.services.pull_request_diff_service.GitHubOAuthService.get_pull_request_files",
            new_callable=AsyncMock,
            return_value=github_files,
        ) as mock_github,
    ):
        result = await PullRequestDiffService(
            db
        ).get_pull_request_diff(
            user_id=user.id,
            pull_request_id=pull_request.id,
        )

    assert result["pull_request_id"] == str(pull_request.id)
    assert result["pr_number"] == 12
    assert result["title"] == "Add authentication"
    assert result["repository"] == "test-user/test-repo"

    assert result["total_files"] == 2
    assert result["total_additions"] == 30
    assert result["total_deletions"] == 3

    assert result["files"][0]["filename"] == "app/auth.py"
    assert result["files"][0]["patch"] == "@@ -1,3 +1,10 @@"
    assert result["head_sha"] == "a" * 40
    assert result["base_sha"] == "b" * 40

    assert mock_metadata.await_count == 2

    mock_github.assert_awaited_once_with(
        access_token="github_test_token",
        owner="test-user",
        repo="test-repo",
        pull_number=12,
    )



@pytest.mark.anyio
async def test_get_pull_request_diff_rejects_other_user(
    db,
    setup_pull_request,
):
    user, connection, repository, pull_request = setup_pull_request

    other_user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"other_diff_user_{uuid4().hex[:8]}",
    )
    db.add(other_user)
    db.flush()

    other_connection = GitHubOAuthConnection(
        user_id=other_user.id,
        encrypted_access_token="another_encrypted_test_token",
    )
    db.add(other_connection)
    db.flush()

    with pytest.raises(
        ValueError,
        match="Pull request not found or access denied",
    ):
        await PullRequestDiffService(
            db
        ).get_pull_request_diff(
            user_id=other_user.id,
            pull_request_id=pull_request.id,
        )


@pytest.mark.anyio
async def test_get_pull_request_diff_rejects_missing_connection(db):
    user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"no_diff_connection_{uuid4().hex[:8]}",
    )
    db.add(user)
    db.flush()

    with pytest.raises(
        ValueError,
        match="GitHub OAuth connection not found",
    ):
        await PullRequestDiffService(
            db
        ).get_pull_request_diff(
            user_id=user.id,
            pull_request_id=uuid4(),
        )


@pytest.mark.anyio
async def test_get_pull_request_diff_handles_missing_patch(
    db,
    setup_pull_request,
):
    user, connection, repository, pull_request = setup_pull_request

    github_files = [
        {
            "filename": "assets/image.png",
            "status": "added",
            "additions": 0,
            "deletions": 0,
            "changes": 0,
        }
    ]

    with (
        patch(
            "app.services.pull_request_diff_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.pull_request_diff_service.GitHubOAuthService.get_pull_request",
            new_callable=AsyncMock,
            side_effect=[
                {
                    "head_sha": "a" * 40,
                    "base_sha": "b" * 40,
                },
                {
                    "head_sha": "a" * 40,
                    "base_sha": "b" * 40,
                },
            ],
        ),
        patch(
            "app.services.pull_request_diff_service.GitHubOAuthService.get_pull_request_files",
            new_callable=AsyncMock,
            return_value=github_files,
        ),
    ):
        result = await PullRequestDiffService(
            db
        ).get_pull_request_diff(
            user_id=user.id,
            pull_request_id=pull_request.id,
        )

    assert result["total_files"] == 1
    assert result["files"][0]["patch"] is None


@pytest.mark.anyio
async def test_get_pull_request_diff_rejects_invalid_file_data(
    db,
    setup_pull_request,
):
    user, connection, repository, pull_request = setup_pull_request

    github_files = [
        {
            "filename": "app/auth.py",
            "status": "modified",
            "additions": -1,
            "deletions": 0,
            "changes": 1,
            "patch": "invalid",
        }
    ]

    with (
        patch(
            "app.services.pull_request_diff_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.pull_request_diff_service.GitHubOAuthService.get_pull_request",
            new_callable=AsyncMock,
            side_effect=[
                {
                    "head_sha": "a" * 40,
                    "base_sha": "b" * 40,
                },
                {
                    "head_sha": "a" * 40,
                    "base_sha": "b" * 40,
                },
            ],
        ),
        patch(
            "app.services.pull_request_diff_service.GitHubOAuthService.get_pull_request_files",
            new_callable=AsyncMock,
            return_value=github_files,
        ),
    ):
        with pytest.raises(
            ValueError,
            match="GitHub returned invalid pull request file data",
        ):
            await PullRequestDiffService(
                db
            ).get_pull_request_diff(
                user_id=user.id,
                pull_request_id=pull_request.id,
            )

@pytest.mark.anyio
async def test_get_pull_request_diff_rejects_changed_head_sha(
    db,
    setup_pull_request,
):
    user, connection, repository, pull_request = setup_pull_request

    initial_metadata = {
        "head_sha": "a" * 40,
        "base_sha": "b" * 40,
    }

    changed_metadata = {
        "head_sha": "c" * 40,
        "base_sha": "b" * 40,
    }

    github_files = [
        {
            "filename": "app/auth.py",
            "status": "modified",
            "additions": 1,
            "deletions": 0,
            "changes": 1,
            "patch": "@@ -1,1 +1,2 @@",
        }
    ]

    with (
        patch(
            "app.services.pull_request_diff_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.pull_request_diff_service.GitHubOAuthService.get_pull_request",
            new_callable=AsyncMock,
            side_effect=[
                initial_metadata,
                changed_metadata,
            ],
        ) as mock_metadata,
        patch(
            "app.services.pull_request_diff_service.GitHubOAuthService.get_pull_request_files",
            new_callable=AsyncMock,
            return_value=github_files,
        ) as mock_github,
    ):
        with pytest.raises(
            ValueError,
            match="Pull request changed during diff retrieval",
        ):
            await PullRequestDiffService(
                db
            ).get_pull_request_diff(
                user_id=user.id,
                pull_request_id=pull_request.id,
            )

    assert mock_metadata.await_count == 2
    mock_github.assert_awaited_once()

@pytest.mark.anyio
async def test_get_pull_request_diff_rejects_changed_base_sha(
    db,
    setup_pull_request,
):
    user, connection, repository, pull_request = setup_pull_request

    initial_metadata = {
        "head_sha": "a" * 40,
        "base_sha": "b" * 40,
    }

    changed_metadata = {
        "head_sha": "a" * 40,
        "base_sha": "c" * 40,
    }

    with (
        patch(
            "app.services.pull_request_diff_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.pull_request_diff_service.GitHubOAuthService.get_pull_request",
            new_callable=AsyncMock,
            side_effect=[
                initial_metadata,
                changed_metadata,
            ],
        ),
        patch(
            "app.services.pull_request_diff_service.GitHubOAuthService.get_pull_request_files",
            new_callable=AsyncMock,
            return_value=[],
        ) as mock_github,
    ):
        with pytest.raises(
            ValueError,
            match="Pull request changed during diff retrieval",
        ):
            await PullRequestDiffService(
                db
            ).get_pull_request_diff(
                user_id=user.id,
                pull_request_id=pull_request.id,
            )

    mock_github.assert_awaited_once()