
from uuid import uuid4
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.user import User
from app.models.github_oauth_connection import GitHubOAuthConnection
from app.models.repository import Repository
from app.models.pull_request import PullRequest
from app.services.pull_request_sync_service import PullRequestSyncService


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
        github_username=f"pr_sync_user_{uuid4().hex[:8]}",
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

    return user, connection, repository


def make_github_pr(
    pr_id,
    number,
    title,
    state="open",
    merged_at=None,
):
    return {
        "id": pr_id,
        "number": number,
        "title": title,
        "state": state,
        "merged_at": merged_at,
        "head": {"sha": f"head_sha_{number}"},
        "base": {"sha": f"base_sha_{number}"},
    }


@pytest.mark.anyio
async def test_sync_creates_pull_requests(db, setup_connection):
    user, connection, repository = setup_connection

    github_pull_requests = [
        make_github_pr(940001, 1, "Add authentication"),
        make_github_pr(940002, 2, "Fix database issue"),
    ]

    with (
        patch(
            "app.services.pull_request_sync_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.pull_request_sync_service.GitHubOAuthService.get_repository_pull_requests",
            new_callable=AsyncMock,
            return_value=github_pull_requests,
        ) as mock_github,
    ):
        result = await PullRequestSyncService(
            db
        ).sync_user_pull_requests(user.id)

    assert len(result) == 2
    assert result[0].title == "Add authentication"
    assert result[1].title == "Fix database issue"
    assert all(pr.repository_id == repository.id for pr in result)

    mock_github.assert_awaited_once_with(
        access_token="github_test_token",
        owner="test-user",
        repo="test-repo",
    )


@pytest.mark.anyio
async def test_sync_updates_existing_pull_request(db, setup_connection):
    user, connection, repository = setup_connection

    existing_pr = PullRequest(
        github_pr_id=940003,
        pr_number=3,
        title="Old title",
        state="open",
        head_sha="old_head",
        base_sha="old_base",
        repository_id=repository.id,
    )
    db.add(existing_pr)
    db.flush()

    github_pull_requests = [
        make_github_pr(
            940003,
            3,
            "Updated title",
            state="closed",
        )
    ]

    with (
        patch(
            "app.services.pull_request_sync_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.pull_request_sync_service.GitHubOAuthService.get_repository_pull_requests",
            new_callable=AsyncMock,
            return_value=github_pull_requests,
        ),
    ):
        result = await PullRequestSyncService(
            db
        ).sync_user_pull_requests(user.id)

    assert len(result) == 1
    assert result[0].id == existing_pr.id
    assert result[0].title == "Updated title"
    assert result[0].state == "closed"
    assert result[0].head_sha == "head_sha_3"


@pytest.mark.anyio
async def test_sync_identifies_merged_pull_requests(db, setup_connection):
    user, connection, repository = setup_connection

    github_pull_requests = [
        make_github_pr(
            940004,
            4,
            "Merged feature",
            state="closed",
            merged_at="2026-12-23T10:00:00Z",
        )
    ]

    with (
        patch(
            "app.services.pull_request_sync_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.pull_request_sync_service.GitHubOAuthService.get_repository_pull_requests",
            new_callable=AsyncMock,
            return_value=github_pull_requests,
        ),
    ):
        result = await PullRequestSyncService(
            db
        ).sync_user_pull_requests(user.id)

    assert len(result) == 1
    assert result[0].state == "merged"


@pytest.mark.anyio
async def test_sync_rejects_missing_connection(db):
    user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"no_pr_connection_{uuid4().hex[:8]}",
    )
    db.add(user)
    db.flush()

    with pytest.raises(
        ValueError,
        match="GitHub OAuth connection not found",
    ):
        await PullRequestSyncService(
            db
        ).sync_user_pull_requests(user.id)


@pytest.mark.anyio
async def test_sync_rolls_back_on_invalid_pull_request(
    db,
    setup_connection,
):
    user, connection, repository = setup_connection

    github_pull_requests = [
        make_github_pr(
            940005,
            5,
            "Valid pull request",
        ),
        {
            "id": 940006,
            "number": 6,
            "title": "",
            "state": "open",
            "merged_at": None,
            "head": {"sha": "head_6"},
            "base": {"sha": "base_6"},
        },
    ]

    with (
        patch(
            "app.services.pull_request_sync_service.decrypt_github_token",
            return_value="github_test_token",
        ),
        patch(
            "app.services.pull_request_sync_service.GitHubOAuthService.get_repository_pull_requests",
            new_callable=AsyncMock,
            return_value=github_pull_requests,
        ),
    ):
        with pytest.raises(
            ValueError,
            match="GitHub returned invalid pull request data",
        ):
            await PullRequestSyncService(
                db
            ).sync_user_pull_requests(user.id)

    assert (
        db.query(PullRequest)
        .filter(PullRequest.repository_id == repository.id)
        .count()
        == 0
    )

def test_get_user_pull_requests_returns_user_pull_requests(
    db, setup_connection
):
    user, connection, repository = setup_connection

    first_pr = PullRequest(
        github_pr_id=950001,
        pr_number=1,
        title="Add authentication",
        state="open",
        head_sha="head_1",
        base_sha="base_1",
        repository_id=repository.id,
    )

    second_pr = PullRequest(
        github_pr_id=950002,
        pr_number=2,
        title="Fix database issue",
        state="merged",
        head_sha="head_2",
        base_sha="base_2",
        repository_id=repository.id,
    )

    db.add_all([first_pr, second_pr])
    db.flush()

    result = PullRequestSyncService(
        db
    ).get_user_pull_requests(user.id)

    assert len(result) == 2
    assert {pr.title for pr in result} == {
        "Add authentication",
        "Fix database issue",
    }
    assert all(
        pr.repository_id == repository.id
        for pr in result
    )


def test_get_user_pull_requests_excludes_other_users(
    db, setup_connection
):
    user, connection, repository = setup_connection

    own_pr = PullRequest(
        github_pr_id=950003,
        pr_number=3,
        title="My pull request",
        state="open",
        head_sha="head_3",
        base_sha="base_3",
        repository_id=repository.id,
    )
    db.add(own_pr)

    other_user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"other_pr_user_{uuid4().hex[:8]}",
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
        full_name="another-user/another-repo",
        default_branch="main",
        is_private=False,
        github_oauth_connection_id=other_connection.id,
    )
    db.add(other_repository)
    db.flush()

    other_pr = PullRequest(
        github_pr_id=950004,
        pr_number=4,
        title="Another user's pull request",
        state="open",
        head_sha="head_4",
        base_sha="base_4",
        repository_id=other_repository.id,
    )
    db.add(other_pr)
    db.flush()

    result = PullRequestSyncService(
        db
    ).get_user_pull_requests(user.id)

    assert len(result) == 1
    assert result[0].id == own_pr.id
    assert result[0].title == "My pull request"


def test_get_user_pull_requests_rejects_missing_connection(db):
    user = User(
        github_user_id=uuid4().int % 1_000_000_000 + 1,
        github_username=f"no_pr_connection_{uuid4().hex[:8]}",
    )
    db.add(user)
    db.flush()

    with pytest.raises(
        ValueError,
        match="GitHub OAuth connection not found",
    ):
        PullRequestSyncService(
            db
        ).get_user_pull_requests(user.id)