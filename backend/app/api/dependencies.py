from uuid import UUID

from fastapi import (
    Cookie,
    Depends,
    HTTPException,
    Request,
    status,
)
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import verify_access_token
from app.services.user_service import UserService


settings = get_settings()

# Extract Bearer token from the Authorization header.
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    access_token: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    """
    Authenticate using a Bearer token or an HttpOnly access-token cookie.

    Cookie-authenticated state-changing requests require a trusted Origin.
    """

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing authentication token.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    # Bearer authentication is intended for API clients.
    is_cookie_auth = credentials is None

    token = (
        credentials.credentials
        if credentials is not None
        else access_token
    )

    if not token:
        raise unauthorized

    user_id: UUID | None = verify_access_token(token)

    if user_id is None:
        raise unauthorized

    user_service = UserService(db)
    user = user_service.get_user(user_id)

    if user is None:
        raise unauthorized

    # Validate Origin only after cookie authentication succeeds.
    if is_cookie_auth and request.method in {
        "POST", "PUT", "PATCH", "DELETE"
    }:
        origin = request.headers.get("origin")

        if origin != settings.FRONTEND_URL:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Invalid or missing request origin.",
            )

    return user