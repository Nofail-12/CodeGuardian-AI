
import pytest

from app.core.database import SessionLocal
from app.models.user import User
from app.models.github_oauth_connection import GitHubOAuthConnection
from app.repositories.repository_repository import RepositoryRepository


@pytest.fixture
def db():
    session = SessionLocal()

    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def setup_connection(db):
    user = User(
        github_user_id=910001,
        github_username="repository_test_user",
    )
    db.add(user)
    db.flush()

    connection = GitHubOAuthConnection(
        user_id=user.id,
        encrypted_access_token="encrypted_test_token",
    )
    db.add(connection)
    db.flush()

    return connection


def test_create_repository(db, setup_connection):
    repository = RepositoryRepository(db).create(
        github_repo_id=923451,
        full_name="test-user/test-repo",
        default_branch="main",
        is_private=False,
        connection_id=setup_connection.id,
    )

    assert repository.github_repo_id == 923451
    assert repository.full_name == "test-user/test-repo"
    assert repository.is_private is False
    assert repository.github_oauth_connection_id == setup_connection.id


def test_get_by_github_id(db, setup_connection):
    repository = RepositoryRepository(db).create(
        github_repo_id=923452,
        full_name="test-user/repo-two",
        default_branch="main",
        is_private=True,
        connection_id=setup_connection.id,
    )

    result = RepositoryRepository(db).get_by_github_id(923452)

    assert result is not None
    assert result.id == repository.id
    assert result.full_name == "test-user/repo-two"


def test_get_by_oauth_connection_id(db, setup_connection):
    RepositoryRepository(db).create(
        github_repo_id=923453,
        full_name="test-user/repo-three",
        default_branch="develop",
        is_private=False,
        connection_id=setup_connection.id,
    )

    result = RepositoryRepository(
        db
    ).get_by_oauth_connection_id(setup_connection.id)

    assert len(result) == 1
    assert result[0].github_repo_id == 923453


def test_update_repository(db, setup_connection):
    repository = RepositoryRepository(db).create(
        github_repo_id=923454,
        full_name="old-name/repo",
        default_branch="main",
        is_private=False,
        connection_id=setup_connection.id,
    )

    result = RepositoryRepository(db).update(
        repository=repository,
        full_name="new-name/repo",
        default_branch="develop",
        is_private=True,
        connection_id=setup_connection.id,
    )

    assert result.full_name == "new-name/repo"
    assert result.default_branch == "develop"
    assert result.is_private is True
