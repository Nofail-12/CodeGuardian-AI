
from uuid import uuid4

import pytest

from app.core.database import SessionLocal
from app.models.user import User
from app.models.github_oauth_connection import GitHubOAuthConnection
from app.repositories.repository_repository import RepositoryRepository
from app.repositories.pull_request_repository import PullRequestRepository


@pytest.fixture
def db():
    session = SessionLocal()

    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def setup_repository(db):
    user = User(
        github_user_id=uuid4().int % 2_000_000_000,
        github_username=f"pr_test_{uuid4().hex[:12]}",
    )
    db.add(user)
    db.flush()

    connection = GitHubOAuthConnection(
        user_id=user.id,
        encrypted_access_token="encrypted_test_token",
    )
    db.add(connection)
    db.flush()

    repository = RepositoryRepository(db).create(
        github_repo_id=uuid4().int % 2_000_000_000,
        full_name=f"test-user/repo-{uuid4().hex[:8]}",
        default_branch="main",
        is_private=False,
        connection_id=connection.id,
    )

    return repository


def test_create_pull_request(db, setup_repository):
    pull_request = PullRequestRepository(db).create(
        github_pr_id=uuid4().int % 2_000_000_000,
        pr_number=1,
        title="Add authentication",
        state="open",
        head_sha="head_sha_123",
        base_sha="base_sha_123",
        repository_id=setup_repository.id,
    )

    assert pull_request.title == "Add authentication"
    assert pull_request.state == "open"
    assert pull_request.repository_id == setup_repository.id
    assert pull_request.head_sha == "head_sha_123"


def test_get_by_github_id(db, setup_repository):
    github_pr_id = uuid4().int % 2_000_000_000

    pull_request = PullRequestRepository(db).create(
        github_pr_id=github_pr_id,
        pr_number=2,
        title="Fix database issue",
        state="open",
        head_sha="head_456",
        base_sha="base_456",
        repository_id=setup_repository.id,
    )

    result = PullRequestRepository(db).get_by_github_id(
        github_pr_id
    )

    assert result is not None
    assert result.id == pull_request.id
    assert result.title == "Fix database issue"


def test_get_by_repository_id(db, setup_repository):
    repository = PullRequestRepository(db)

    repository.create(
        github_pr_id=uuid4().int % 2_000_000_000,
        pr_number=1,
        title="First PR",
        state="open",
        head_sha="head_1",
        base_sha="base_1",
        repository_id=setup_repository.id,
    )

    repository.create(
        github_pr_id=uuid4().int % 2_000_000_000,
        pr_number=2,
        title="Second PR",
        state="closed",
        head_sha="head_2",
        base_sha="base_2",
        repository_id=setup_repository.id,
    )

    result = repository.get_by_repository_id(setup_repository.id)

    assert len(result) == 2
    assert result[0].pr_number == 2
    assert result[1].pr_number == 1


def test_update_pull_request(db, setup_repository):
    repository = PullRequestRepository(db)

    pull_request = repository.create(
        github_pr_id=uuid4().int % 2_000_000_000,
        pr_number=3,
        title="Old title",
        state="open",
        head_sha="old_head",
        base_sha="old_base",
        repository_id=setup_repository.id,
    )

    result = repository.update(
        pull_request=pull_request,
        title="Updated title",
        state="merged",
        head_sha="new_head",
        base_sha="new_base",
    )

    assert result.title == "Updated title"
    assert result.state == "merged"
    assert result.head_sha == "new_head"
    assert result.base_sha == "new_base"

def test_get_by_id_and_connection_id(db, setup_repository):
    pull_request = PullRequestRepository(db).create(
        github_pr_id=uuid4().int % 2_000_000_000,
        pr_number=10,
        title="Add diff extraction",
        state="open",
        head_sha="head_123",
        base_sha="base_123",
        repository_id=setup_repository.id,
    )

    result = PullRequestRepository(db).get_by_id_and_connection_id(
        pull_request.id,
        setup_repository.oauth_connection.id,
    )

    assert result is not None
    assert result.id == pull_request.id


def test_get_by_id_and_connection_id_rejects_other_connection(
    db,
    setup_repository,
):
    pull_request = PullRequestRepository(db).create(
        github_pr_id=uuid4().int % 2_000_000_000,
        pr_number=11,
        title="Private pull request",
        state="open",
        head_sha="head_456",
        base_sha="base_456",
        repository_id=setup_repository.id,
    )

    result = PullRequestRepository(db).get_by_id_and_connection_id(
        pull_request.id,
        uuid4(),
    )

    assert result is None
