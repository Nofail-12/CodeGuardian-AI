import secrets
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings


settings = get_settings()


class GitHubOAuthService:
    """
    Handles GitHub OAuth authorization and API communication.
    """

    AUTHORIZATION_URL = "https://github.com/login/oauth/authorize"
    TOKEN_URL = "https://github.com/login/oauth/access_token"
    USER_URL = "https://api.github.com/user"
    EMAILS_URL = "https://api.github.com/user/emails"

    @staticmethod
    def generate_state() -> str:
        return secrets.token_urlsafe(32)

    @staticmethod
    def verify_state(
        received_state: str,
        stored_state: str | None,
    ) -> bool:
        if not received_state or not stored_state:
            return False

        return secrets.compare_digest(
            received_state,
            stored_state,
        )

    @staticmethod
    def get_authorization_url(state: str) -> str:
        if not settings.GITHUB_CLIENT_ID:
            raise RuntimeError("GITHUB_CLIENT_ID is not configured.")

        if not settings.GITHUB_REDIRECT_URI:
            raise RuntimeError("GITHUB_REDIRECT_URI is not configured.")

        params = {
            "client_id": settings.GITHUB_CLIENT_ID,
            "redirect_uri": settings.GITHUB_REDIRECT_URI,
            "scope": "read:user user:email",
            "state": state,
        }

        return f"{GitHubOAuthService.AUTHORIZATION_URL}?{urlencode(params)}"

    @staticmethod
    async def exchange_code(code: str) -> str:
        """
        Exchange GitHub authorization code for an access token.
        """

        if not settings.GITHUB_CLIENT_ID or not settings.GITHUB_CLIENT_SECRET:
            raise RuntimeError("GitHub OAuth credentials are not configured.")

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.post(
                GitHubOAuthService.TOKEN_URL,
                headers={
                    "Accept": "application/json",
                },
                data={
                    "client_id": settings.GITHUB_CLIENT_ID,
                    "client_secret": settings.GITHUB_CLIENT_SECRET,
                    "code": code,
                    "redirect_uri": settings.GITHUB_REDIRECT_URI,
                },
            )

            response.raise_for_status()
            data = response.json()

        access_token = data.get("access_token")

        if not access_token:
            raise ValueError("GitHub did not return an access token.")

        return access_token

    @staticmethod
    async def get_github_user(access_token: str) -> dict:
        """
        Retrieve the authenticated GitHub user's profile.
        """

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                GitHubOAuthService.USER_URL,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )

            response.raise_for_status()

        return response.json()

    @staticmethod
    async def get_primary_email(access_token: str) -> str | None:
        """
        Retrieve the user's primary verified GitHub email.
        """

        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(
                GitHubOAuthService.EMAILS_URL,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Accept": "application/vnd.github+json",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )

            response.raise_for_status()

        emails = response.json()

        for email in emails:
            if email.get("primary") and email.get("verified"):
                return email.get("email")

        return None