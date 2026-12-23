import pytest
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.user import User
from app.services.user_service import UserService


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
def service(db):
    return UserService(db)


def test_create_user(service, db):
    user = service.create_user(
        github_user_id=910001,
        github_username="service_user",
        email="service_user@example.com",
    )

    assert user.id is not None
    assert user.github_username == "service_user"
    assert db.get(User, user.id) is not None

    db.rollback()


def test_get_user(service, db):
    user = User(
        github_user_id=910002,
        github_username="get_user_test",
    )
    db.add(user)
    db.commit()

    result = service.get_user(user.id)

    assert result is not None
    assert result.github_username == "get_user_test"

    db.rollback()


def test_get_user_by_github_id(service, db):
    user = User(
        github_user_id=910003,
        github_username="github_lookup_test",
    )
    db.add(user)
    db.commit()

    result = service.get_user_by_github_id(910003)

    assert result is not None
    assert result.id == user.id

    db.rollback()


def test_get_all_users(service, db):
    user = User(
        github_user_id=910004,
        github_username="list_service_test",
    )
    db.add(user)
    db.commit()

    result = service.get_all_users()

    assert any(item.id == user.id for item in result)

    db.rollback()


def test_update_user(service, db):
    user = User(
        github_user_id=910005,
        github_username="old_service_name",
    )
    db.add(user)
    db.commit()

    updated = service.update_user(
        user,
        github_username="new_service_name",
    )

    assert updated.github_username == "new_service_name"

    db.rollback()


def test_delete_user(service, db):
    user = User(
        github_user_id=910006,
        github_username="delete_service_test",
    )
    db.add(user)
    db.commit()

    user_id = user.id

    service.delete_user(user)

    assert db.get(User, user_id) is None

    db.rollback()


def test_duplicate_github_id(service, db):
    user = User(
        github_user_id=910007,
        github_username="original_user",
    )
    db.add(user)
    db.commit()

    with pytest.raises(ValueError, match="already exists"):
        service.create_user(
            github_user_id=910007,
            github_username="duplicate_user",
        )

    assert service.get_user_by_github_id(910007) is not None

    db.rollback()
