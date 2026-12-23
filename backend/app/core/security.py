from datetime import datetime, timedelta, timezone
from uuid import UUID

import jwt

from app.core.config import get_settings


settings = get_settings()


def create_access_token(user_id: UUID) -> str:
    """
    Generate a signed JWT access token for a user.
    """

    if not settings.JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY is not configured.")

    now = datetime.now(timezone.utc)

    expires_at = now + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expires_at,
    }

    token = jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )

    return token


def verify_access_token(token: str) -> UUID | None:
    """
    Verify a JWT access token and return its user ID.

    Returns None if the token is invalid or expired.
    """

    if not settings.JWT_SECRET_KEY:
        raise RuntimeError("JWT_SECRET_KEY is not configured.")

    try:
        payload = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
        )

        user_id = payload.get("sub")

        if not user_id:
            return None

        return UUID(user_id)

    except (jwt.InvalidTokenError, ValueError, TypeError):
        return None