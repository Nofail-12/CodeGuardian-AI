
from unittest.mock import MagicMock, patch
from uuid import uuid4

import pytest

from app.services.github_oauth_connection_service import (
    GitHubOAuthConnectionService,
)


@pytest.fixture
def db():
    return MagicMock()


@pytest.fixture
def service(db):
    return GitHubOAuthConnectionService(db)


def test_save_connection_creates_new_connection(service, db):
    user_id = uuid4()

    fake_connection = MagicMock()

    with (
        patch.object(
            service.repository,
            "get_by_user_id",
            return_value=None,
        ),
        patch.object(
            service.repository,
            "create",
            return_value=fake_connection,
        ) as mock_create,
        patch(
            "app.services.github_oauth_connection_service.encrypt_github_token",
            return_value="encrypted_token",
        ),
    ):
        result = service.save_connection(
            user_id=user_id,
            access_token="github_token",
            scopes="repo read:user",
            token_type="bearer",
        )

    mock_create.assert_called_once_with(
        user_id=user_id,
        encrypted_access_token="encrypted_token",
        scopes="repo read:user",
        token_type="bearer",
    )

    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(fake_connection)

    assert result is fake_connection


def test_save_connection_updates_existing_connection(service, db):
    user_id = uuid4()

    existing_connection = MagicMock()

    with (
        patch.object(
            service.repository,
            "get_by_user_id",
            return_value=existing_connection,
        ),
        patch.object(
            service.repository,
            "update",
            return_value=existing_connection,
        ) as mock_update,
        patch(
            "app.services.github_oauth_connection_service.encrypt_github_token",
            return_value="new_encrypted_token",
        ),
    ):
        result = service.save_connection(
            user_id=user_id,
            access_token="new_github_token",
            scopes="repo",
            token_type="bearer",
        )

    mock_update.assert_called_once_with(
        connection=existing_connection,
        encrypted_access_token="new_encrypted_token",
        scopes="repo",
        token_type="bearer",
    )

    db.commit.assert_called_once()
    db.refresh.assert_called_once_with(existing_connection)

    assert result is existing_connection


def test_save_connection_rejects_empty_token(service, db):
    with pytest.raises(
        ValueError,
        match="GitHub access token cannot be empty.",
    ):
        service.save_connection(
            user_id=uuid4(),
            access_token="",
        )

    db.commit.assert_not_called()


def test_save_connection_rolls_back_on_failure(service, db):
    with (
        patch(
            "app.services.github_oauth_connection_service.encrypt_github_token",
            side_effect=RuntimeError("Encryption failed"),
        ),
        pytest.raises(RuntimeError, match="Encryption failed"),
    ):
        service.save_connection(
            user_id=uuid4(),
            access_token="github_token",
        )

    db.rollback.assert_called_once()
    db.commit.assert_not_called()
