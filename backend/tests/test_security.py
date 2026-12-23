import uuid
from datetime import datetime, timedelta, timezone

import jwt

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    verify_access_token,
)


def test_create_access_token():
    user_id = uuid.uuid4()

    token = create_access_token(user_id)

    assert isinstance(token, str)
    assert len(token) > 0


def test_verify_valid_access_token():
    user_id = uuid.uuid4()

    token = create_access_token(user_id)

    result = verify_access_token(token)

    assert result == user_id


def test_verify_invalid_access_token():
    result = verify_access_token("invalid.token.value")

    assert result is None


def test_verify_expired_access_token():
    settings = get_settings()

    user_id = uuid.uuid4()

    payload = {
        "sub": str(user_id),
        "iat": datetime.now(timezone.utc) - timedelta(minutes=10),
        "exp": datetime.now(timezone.utc) - timedelta(minutes=5),
    }

    expired_token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    result = verify_access_token(expired_token)

    assert result is None


def test_verify_token_with_wrong_secret():
    user_id = uuid.uuid4()

    token = jwt.encode(
        {"sub": str(user_id)},
        "incorrect-secret-key-for-testing-only-32-bytes",
        algorithm="HS256",
    )

    result = verify_access_token(token)

    assert result is None