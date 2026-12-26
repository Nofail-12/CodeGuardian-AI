
import httpx

from app.api.dependencies import get_current_user

from datetime import timedelta

from app.core.config import get_settings

from fastapi import APIRouter, Cookie, Depends, HTTPException
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import create_access_token
from app.services.github_oauth_service import GitHubOAuthService
from app.services.user_service import UserService

from app.services.github_oauth_connection_service import (
    GitHubOAuthConnectionService,
)



router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)

settings = get_settings()

def oauth_error(detail: str, status_code: int = 400):
    """Return an OAuth error and clear the temporary state cookie."""

    response = JSONResponse(
        status_code=status_code,
        content={"detail": detail},
    )

    response.delete_cookie(
        key="oauth_state",
        path="/api/v1/auth",
    )

    response.headers["Cache-Control"] = "no-store"

    return response


@router.get("/github")
def github_login():
    """Start GitHub OAuth authentication."""

    try:
        state = GitHubOAuthService.generate_state()

        authorization_url = (
            GitHubOAuthService.get_authorization_url(state)
        )

        response = RedirectResponse(
            url=authorization_url,
            status_code=302,
        )

        response.set_cookie(
            key="oauth_state",
            value=state,
            httponly=True,
            secure=False,
            samesite="lax",
            max_age=600,
            path="/api/v1/auth",
        )

        return response

    except RuntimeError as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        ) from exc


@router.get("/callback")
async def github_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    oauth_state: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
):
    """Handle GitHub OAuth callback and authenticate the user."""

    # Validate OAuth state to prevent CSRF attacks.
    if not GitHubOAuthService.verify_state(state, oauth_state):
        return oauth_error("Invalid or expired OAuth state.")

    if error:
        return oauth_error("GitHub authorization was not completed.")

    if not code:
        return oauth_error("Authorization code is missing.")

    try:
        # Exchange authorization code for GitHub access token.
        token_data = await GitHubOAuthService.exchange_code_with_metadata(
            code
        )

        github_token = token_data["access_token"]

        # Retrieve GitHub account information.
        profile = await GitHubOAuthService.get_github_user(
            github_token
        )

        github_user_id = profile.get("id")
        github_username = profile.get("login")

        if not isinstance(github_user_id, int) or not github_username:
            return oauth_error("Invalid GitHub profile information.", 502)

        email = await GitHubOAuthService.get_primary_email(
            github_token
        )

        # Find an existing user or create a new account.
        user_service = UserService(db)

        user = user_service.get_user_by_github_id(
            github_user_id
        )

        if user:
            user = user_service.update_user(
                user,
                github_username=github_username,
                email=email if email else user.email,
                avatar_url=profile.get("avatar_url") or user.avatar_url,
            )
        else:
            user = user_service.create_user(
                github_user_id=github_user_id,
                github_username=github_username,
                email=email,
                avatar_url=profile.get("avatar_url"),
            )

        # Save the GitHub token securely (encrypted at rest).
        connection_service = GitHubOAuthConnectionService(db)

        connection_service.save_connection(
            user_id=user.id,
            access_token=github_token,
            scopes=token_data.get("scope"),
            token_type=token_data.get("token_type", "bearer"),
        )

        # Generate our application's JWT.
        access_token = create_access_token(user.id)

        response = RedirectResponse(
            url=f"{settings.FRONTEND_URL}/dashboard",
            status_code=303,
        )

        response.set_cookie(
            key="access_token",
            value=access_token,
            httponly=True,
            secure=settings.ENVIRONMENT == "production",
            samesite="lax",
            max_age=int(
                timedelta(
                    minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
                ).total_seconds()
            ),
            path="/",
        )

        response.delete_cookie(
            key="oauth_state",
            path="/api/v1/auth",
        )

        response.headers["Cache-Control"] = "no-store"

        return response

    except httpx.HTTPError:
        return oauth_error(
            "Unable to communicate with GitHub. Please try again.",
            502,
        )

    except ValueError:
        return oauth_error(
            "Unable to complete account authentication.",
            400,
        )

@router.get("/me")
def get_authenticated_user(
    current_user=Depends(get_current_user),
):
    """
    Return the profile of the currently authenticated user.
    """

    return {
        "id": str(current_user.id),
        "github_username": current_user.github_username,
        "email": current_user.email,
        "avatar_url": current_user.avatar_url,
    }

@router.post("/logout")
def logout(
    current_user=Depends(get_current_user),
):
    """Log out the current user by clearing the authentication cookie."""

    response = JSONResponse(
        content={"message": "Successfully logged out."},
    )

    response.delete_cookie(
        key="access_token",
        path="/",
        httponly=True,
        secure=settings.ENVIRONMENT == "production",
        samesite="lax",
    )

    response.headers["Cache-Control"] = "no-store"

    return response
