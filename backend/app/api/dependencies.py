
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import verify_access_token
from app.services.user_service import UserService


# Extract Bearer token from the Authorization header.
bearer_scheme = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(
        bearer_scheme
    ),
    db: Session = Depends(get_db),
):
    """
    Authenticate the request using a JWT access token.

    Returns the authenticated user if the token is valid.
    """

    unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or missing authentication token.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None:
        raise unauthorized

    user_id: UUID | None = verify_access_token(
        credentials.credentials
    )

    if user_id is None:
        raise unauthorized

    user_service = UserService(db)

    user = user_service.get_user(user_id)

    if user is None:
        raise unauthorized

    return user
