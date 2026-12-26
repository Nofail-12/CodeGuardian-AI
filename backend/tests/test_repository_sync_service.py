from uuid import uuid4
from unittest.mock import AsyncMock, patch

import pytest

from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.user import User
from app.models.github_oauth_connection import GitHubOAuthConnection
from app.models.repository import Repository
from app.services.repository_sync_service import RepositorySyncService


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
def setup_connection(db):
    user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"sync_test_user_{uuid4().hex[:8]}",
    )
    db.add(user)
    db.flush()

    connection = GitHubOAuthConnection(
        user_id=user.id,
        encrypted_access_token="encrypted_test_token",
    )
    db.add(connection)
    db.flush()

    return user, connection


@pytest.mark.anyio
async def test_sync_creates_new_repositories(db, setup_connection):
    user, connection = setup_connection
    repo_id = uuid4().int % 1_000_000_000 + 1

    github_repositories = [
        {
            "id": repo_id,
            "full_name": "test-user/public-repo",
            "default_branch": "main",
            "private": False,
        },
        {
            "id": repo_id+1,
            "full_name": "test-user/private-repo",
            "default_branch": "develop",
            "private": True,
        },
    ]

    with (
        patch(
            "app.services.repository_sync_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.repository_sync_service.GitHubOAuthService.get_user_repositories",
            new_callable=AsyncMock,
            return_value=github_repositories,
        ),
    ):
        result = await RepositorySyncService(
            db
        ).sync_user_repositories(user.id)

    assert len(result) == 2
    assert result[0].full_name == "test-user/public-repo"
    assert result[1].is_private is True
    assert all(
        repo.github_oauth_connection_id == connection.id
        for repo in result
    )


@pytest.mark.anyio
async def test_sync_updates_existing_repository(db, setup_connection):
    user, connection = setup_connection

    existing_repository = Repository(
        github_repo_id=930003,
        full_name="old-name/repo",
        default_branch="main",
        is_private=False,
        github_oauth_connection_id=connection.id,
    )
    db.add(existing_repository)
    db.flush()

    github_repositories = [
        {
            "id": 930003,
            "full_name": "new-name/repo",
            "default_branch": "develop",
            "private": True,
        }
    ]

    with (
        patch(
            "app.services.repository_sync_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.repository_sync_service.GitHubOAuthService.get_user_repositories",
            new_callable=AsyncMock,
            return_value=github_repositories,
        ),
    ):
        result = await RepositorySyncService(
            db
        ).sync_user_repositories(user.id)

    assert len(result) == 1
    assert result[0].id == existing_repository.id
    assert result[0].full_name == "new-name/repo"
    assert result[0].default_branch == "develop"
    assert result[0].is_private is True


@pytest.mark.anyio
async def test_sync_rejects_missing_connection(db):
    user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"no_connection_user_{uuid4().hex[:8]}",
    )
    db.add(user)
    db.flush()

    with pytest.raises(
        ValueError,
        match="GitHub OAuth connection not found",
    ):
        await RepositorySyncService(
            db
        ).sync_user_repositories(user.id)


@pytest.mark.anyio
async def test_sync_rolls_back_on_github_api_failure(db, setup_connection):
    user, connection = setup_connection

    with (
        patch(
            "app.services.repository_sync_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.repository_sync_service.GitHubOAuthService.get_user_repositories",
            new_callable=AsyncMock,
            side_effect=RuntimeError("GitHub API failure"),
        ),
    ):
        with pytest.raises(RuntimeError, match="GitHub API failure"):
            await RepositorySyncService(
                db
            ).sync_user_repositories(user.id)

    assert (
        db.query(Repository)
        .filter(
            Repository.github_oauth_connection_id == connection.id
        )
        .count()
        == 0
    )

def test_get_user_repositories_returns_only_user_repositories(
    db, setup_connection
):
    user, connection = setup_connection

    # Create a repository belonging to the authenticated user.
    user_repository = Repository(
        github_repo_id=uuid4().int % 1_000_000_000 + 1,
        full_name="test-user/my-repo",
        default_branch="main",
        is_private=False,
        github_oauth_connection_id=connection.id,
    )
    db.add(user_repository)

    # Create another user and their separate GitHub connection.
    other_user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"other_user_{uuid4().hex[:8]}",
    )
    db.add(other_user)
    db.flush()

    other_connection = GitHubOAuthConnection(
        user_id=other_user.id,
        encrypted_access_token="another_encrypted_token",
    )
    db.add(other_connection)
    db.flush()

    other_repository = Repository(
        github_repo_id=uuid4().int % 1_000_000_000 + 1,
        full_name="another-user/secret-repo",
        default_branch="main",
        is_private=True,
        github_oauth_connection_id=other_connection.id,
    )
    db.add(other_repository)
    db.flush()

    result = RepositorySyncService(db).get_user_repositories(
        user.id
    )

    assert len(result) == 1
    assert result[0].id == user_repository.id
    assert result[0].full_name == "test-user/my-repo"


def test_get_user_repositories_rejects_missing_connection(db):
    user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"no_connection_{uuid4().hex[:8]}",
    )
    db.add(user)
    db.flush()

    with pytest.raises(
        ValueError,
        match="GitHub OAuth connection not found",
    ):
        RepositorySyncService(db).get_user_repositories(
            user.id
        )