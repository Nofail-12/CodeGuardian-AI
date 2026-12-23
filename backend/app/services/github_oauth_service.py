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
    REPOSITORIES_URL = "https://api.github.com/user/repos"

    PULL_REQUESTS_URL = (
        "https://api.github.com/repos/{owner}/{repo}/pulls"
    )

    PULL_REQUEST_FILES_URL = (
        "https://api.github.com/repos/{owner}/{repo}/pulls/{pull_number}/files"
    )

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
            "scope": "read:user user:email repo",
            "state": state,
        }

        return f"{GitHubOAuthService.AUTHORIZATION_URL}?{urlencode(params)}"


    @staticmethod
    async def exchange_code_with_metadata(code: str) -> dict:
        """
        Exchange authorization code for a GitHub access token
        and return its metadata.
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

        return {
            "access_token": access_token,
            "scope": data.get("scope", ""),
            "token_type": data.get("token_type", "bearer"),
        }

    @staticmethod
    async def exchange_code(code: str) -> str:
        """
        Exchange authorization code and return only the access token.

        Kept for compatibility with existing callers.
        """

        token_data = await GitHubOAuthService.exchange_code_with_metadata(
            code
        )

        return token_data["access_token"]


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


    @staticmethod
    async def get_user_repositories(access_token: str) -> list[dict]:
        """
        Retrieve all repositories accessible to the authenticated user.

        Includes owned, collaborative, and organization repositories,
        both public and private.
        """

        repositories = []
        page = 1

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        params = {
            "visibility": "all",
            "affiliation": "owner,collaborator,organization_member",
            "sort": "updated",
            "direction": "desc",
            "per_page": 100,
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                params["page"] = page

                response = await client.get(
                    GitHubOAuthService.REPOSITORIES_URL,
                    headers=headers,
                    params=params,
                )

                response.raise_for_status()

                data = response.json()

                if not isinstance(data, list):
                    raise ValueError(
                        "GitHub returned an invalid repository response."
                    )

                repositories.extend(data)

                if len(data) < 100:
                    break

                page += 1

        return repositories

    @staticmethod
    async def get_repository_pull_requests(
        access_token: str,
        owner: str,
        repo: str,
    ) -> list[dict]:
        """
        Retrieve all pull requests for a GitHub repository.

        Includes open, closed, and merged pull requests.
        Handles pagination automatically.
        """

        if not owner or not repo:
            raise ValueError("Repository owner and name are required.")

        pull_requests = []
        page = 1

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        params = {
            "state": "all",
            "sort": "updated",
            "direction": "desc",
            "per_page": 100,
        }

        url = GitHubOAuthService.PULL_REQUESTS_URL.format(
            owner=owner,
            repo=repo,
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                request_params = {
                    **params,
                    "page": page,
                }

                response = await client.get(
                    url,
                    headers=headers,
                    params=request_params,
                )

                response.raise_for_status()

                data = response.json()

                if not isinstance(data, list):
                    raise ValueError(
                        "GitHub returned an invalid pull request response."
                    )

                pull_requests.extend(data)

                if len(data) < 100:
                    break

                page += 1
        return pull_requests
    @staticmethod
    async def get_pull_request_files(
        access_token: str,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> list[dict]:
        """
        Retrieve changed files for a GitHub pull request.

        Handles pagination automatically.
        Patch content may be unavailable for binary or large files.
        """

        if not owner or not owner.strip():
            raise ValueError("Repository owner is required.")

        if not repo or not repo.strip():
            raise ValueError("Repository name is required.")

        if (
            not isinstance(pull_number, int)
            or isinstance(pull_number, bool)
            or pull_number <= 0
        ):
            raise ValueError("Pull request number must be positive.")

        files = []
        page = 1

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        params = {
            "per_page": 100,
        }

        url = GitHubOAuthService.PULL_REQUEST_FILES_URL.format(
            owner=owner.strip(),
            repo=repo.strip(),
            pull_number=pull_number,
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            while True:
                request_params = {
                    **params,
                    "page": page,
                }

                response = await client.get(
                    url,
                    headers=headers,
                    params=request_params,
                )

                response.raise_for_status()

                data = response.json()

                if not isinstance(data, list):
                    raise ValueError(
                        "GitHub returned an invalid pull request files response."
                    )

                files.extend(data)

                if len(data) < 100:
                    break

                page += 1

        return files
