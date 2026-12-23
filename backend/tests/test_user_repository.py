
import uuid

import pytest

from app.core.database import SessionLocal
from app.models.user import User
from app.repositories.user_repository import UserRepository


@pytest.fixture
def db():
    session = SessionLocal()

    try:
        yield session
    finally:
        session.rollback()
        session.close()


@pytest.fixture
def repository(db):
    return UserRepository(db)


def test_create_user(repository, db):
    user = repository.create(
        github_user_id=900001,
        github_username="test_user",
        email="test_user@example.com",
        avatar_url="https://example.com/avatar.png",
    )

    assert user.id is not None
    assert user.github_user_id == 900001
    assert user.github_username == "test_user"

    db.rollback()


def test_get_by_github_id(repository, db):
    user = User(
        github_user_id=900002,
        github_username="github_test_user",
    )

    db.add(user)
    db.flush()

    result = repository.get_by_github_id(900002)

    assert result is not None
    assert result.github_username == "github_test_user"

    db.rollback()


def test_get_by_id(repository, db):
    user = User(
        github_user_id=900003,
        github_username="id_test_user",
    )

    db.add(user)
    db.flush()

    result = repository.get_by_id(user.id)

    assert result is not None
    assert result.id == user.id

    db.rollback()


def test_get_by_username(repository, db):
    user = User(
        github_user_id=900004,
        github_username="username_test",
    )

    db.add(user)
    db.flush()

    result = repository.get_by_username("username_test")

    assert result is not None
    assert result.github_user_id == 900004

    db.rollback()


def test_get_all(repository, db):
    user = User(
        github_user_id=900005,
        github_username="list_test_user",
    )

    db.add(user)
    db.flush()

    result = repository.get_all()

    assert any(item.id == user.id for item in result)

    db.rollback()


def test_update_user(repository, db):
    user = User(
        github_user_id=900006,
        github_username="old_username",
    )

    db.add(user)
    db.flush()

    updated_user = repository.update(
        user,
        github_username="new_username",
    )

    assert updated_user.github_username == "new_username"

    db.rollback()


def test_update_rejects_invalid_field(repository, db):
    user = User(
        github_user_id=900007,
        github_username="safe_user",
    )

    db.add(user)
    db.flush()

    with pytest.raises(ValueError):
        repository.update(user, github_user_id=123)

    db.rollback()


def test_delete_user(repository, db):
    user = User(
        github_user_id=900008,
        github_username="delete_test_user",
    )

    db.add(user)
    db.flush()

    user_id = user.id

    repository.delete(user)

    assert db.get(User, user_id) is None

    db.rollback()
