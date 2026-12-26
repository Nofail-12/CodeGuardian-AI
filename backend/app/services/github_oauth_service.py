import base64
import binascii
import json
import re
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

    PULL_REQUEST_URL = (
        "https://api.github.com/repos/{owner}/{repo}/pulls/{pull_number}"
    )

    PULL_REQUEST_REVIEWS_URL = (
        "https://api.github.com/repos/{owner}/{repo}/pulls/{pull_number}/reviews"
    )

    COMMIT_STATUSES_URL = (
        "https://api.github.com/repos/{owner}/{repo}/statuses/{sha}"
    )

    ISSUE_COMMENTS_URL = (
        "https://api.github.com/repos/{owner}/{repo}/issues/{issue_number}/comments"
    )

    ISSUE_COMMENT_URL = (
        "https://api.github.com/repos/{owner}/{repo}/issues/comments/{comment_id}"
    )

    PULL_REQUEST_FILES_URL = (
        "https://api.github.com/repos/{owner}/{repo}/pulls/{pull_number}/files"
    )

    GIT_TREE_URL = (
        "https://api.github.com/repos/{owner}/{repo}/git/trees/{tree_sha}"
    )

    MAX_GIT_TREE_RESPONSE_BYTES = 8_000_000
    MAX_GIT_TREE_ENTRIES = 500

    GIT_BLOB_URL = (
        "https://api.github.com/repos/{owner}/{repo}/git/blobs/{blob_sha}"
    )

    MAX_GIT_BLOB_RESPONSE_BYTES = 1_500_000
    MAX_GIT_BLOB_CONTENT_BYTES = 1_000_000


    @staticmethod
    async def get_git_blob(
        access_token: str,
        owner: str,
        repo: str,
        blob_sha: str,
    ) -> str:
        """
        Retrieve and decode a bounded UTF-8 Git blob.
        """

        if not owner or not owner.strip():
            raise ValueError("Repository owner is required.")

        if not repo or not repo.strip():
            raise ValueError("Repository name is required.")

        if (
            not isinstance(blob_sha, str)
            or not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", blob_sha)
        ):
            raise ValueError("Invalid Git blob SHA.")

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        url = GitHubOAuthService.GIT_BLOB_URL.format(
            owner=owner.strip(),
            repo=repo.strip(),
            blob_sha=blob_sha,
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            async with client.stream(
                "GET",
                url,
                headers=headers,
            ) as response:
                response.raise_for_status()

                content = bytearray()

                async for chunk in response.aiter_bytes():
                    content.extend(chunk)

                    if len(content) > (
                        GitHubOAuthService.MAX_GIT_BLOB_RESPONSE_BYTES
                    ):
                        raise ValueError(
                            "Git blob response exceeds the allowed size."
                        )

        try:
            data = json.loads(content)
        except (ValueError, UnicodeDecodeError):
            raise ValueError("GitHub returned invalid Git blob JSON.")

        if not isinstance(data, dict):
            raise ValueError("GitHub returned an invalid Git blob response.")

        if data.get("encoding") != "base64":
            raise ValueError("GitHub returned an unsupported blob encoding.")

        if data.get("sha") != blob_sha:
            raise ValueError("GitHub returned a mismatched Git blob SHA.")

        declared_size = data.get("size")

        if (
            not isinstance(declared_size, int)
            or isinstance(declared_size, bool)
            or declared_size < 0
            or declared_size > GitHubOAuthService.MAX_GIT_BLOB_CONTENT_BYTES
        ):
            raise ValueError("GitHub returned an invalid Git blob size.")

        encoded_content = data.get("content")

        if not isinstance(encoded_content, str):
            raise ValueError("GitHub returned invalid Git blob content.")

        encoded_content = "".join(encoded_content.split())

        max_encoded_size = (
            (GitHubOAuthService.MAX_GIT_BLOB_CONTENT_BYTES + 2) // 3
        ) * 4

        if len(encoded_content) > max_encoded_size:
            raise ValueError("Git blob exceeds the allowed file size.")

        try:
            decoded_content = base64.b64decode(
                encoded_content,
                validate=True,
            )
        except (binascii.Error, ValueError):
            raise ValueError("GitHub returned invalid Base64 blob content.")

        if len(decoded_content) > (
            GitHubOAuthService.MAX_GIT_BLOB_CONTENT_BYTES
        ):
            raise ValueError("Git blob exceeds the allowed file size.")

        if len(decoded_content) != declared_size:
            raise ValueError("Git blob size does not match its metadata.")

        try:
            return decoded_content.decode("utf-8")
        except UnicodeDecodeError:
            raise ValueError("Git blob is not valid UTF-8 text.")


    @staticmethod
    async def get_repository_git_tree(
        access_token: str,
        owner: str,
        repo: str,
        tree_sha: str,
    ) -> dict:
        """
        Retrieve a bounded recursive Git tree at an exact commit SHA.
        """

        import json
        import re

        if not owner or not owner.strip():
            raise ValueError("Repository owner is required.")

        if not repo or not repo.strip():
            raise ValueError("Repository name is required.")

        if (
            not isinstance(tree_sha, str)
            or not re.fullmatch(r"[0-9a-fA-F]{40}|[0-9a-fA-F]{64}", tree_sha)
        ):
            raise ValueError("Invalid Git tree SHA.")

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        url = GitHubOAuthService.GIT_TREE_URL.format(
            owner=owner.strip(),
            repo=repo.strip(),
            tree_sha=tree_sha,
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            async with client.stream(
                "GET",
                url,
                headers=headers,
                params={"recursive": "1"},
            ) as response:
                response.raise_for_status()

                content = bytearray()

                async for chunk in response.aiter_bytes():
                    content.extend(chunk)

                    if len(content) > (
                        GitHubOAuthService.MAX_GIT_TREE_RESPONSE_BYTES
                    ):
                        raise ValueError(
                            "Git tree response exceeds the allowed size."
                        )

        try:
            data = json.loads(content)
        except (ValueError, UnicodeDecodeError):
            raise ValueError("GitHub returned invalid Git tree JSON.")

        if not isinstance(data, dict):
            raise ValueError("GitHub returned an invalid Git tree response.")

        tree = data.get("tree")

        if not isinstance(tree, list):
            raise ValueError("GitHub returned an invalid Git tree.")

        if len(tree) > GitHubOAuthService.MAX_GIT_TREE_ENTRIES:
            raise ValueError("Repository contains too many Git tree entries.")

        if data.get("truncated") is not False:
            raise ValueError(
                "GitHub returned a truncated or invalid Git tree."
            )

        return data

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
    async def get_pull_request(
        access_token: str,
        owner: str,
        repo: str,
        pull_number: int,
    ) -> dict:
        """
        Retrieve live metadata for a GitHub pull request.
        """

        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("Repository owner is required.")

        if not isinstance(repo, str) or not repo.strip():
            raise ValueError("Repository name is required.")

        if (
            not isinstance(pull_number, int)
            or isinstance(pull_number, bool)
            or pull_number <= 0
        ):
            raise ValueError("Pull request number must be positive.")

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        url = GitHubOAuthService.PULL_REQUEST_URL.format(
            owner=owner.strip(),
            repo=repo.strip(),
            pull_number=pull_number,
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                url,
                headers=headers,
            )

            response.raise_for_status()
            data = response.json()

        if not isinstance(data, dict):
            raise ValueError(
                "GitHub returned an invalid pull request response."
            )

        head = data.get("head")
        base = data.get("base")

        if not isinstance(head, dict) or not isinstance(base, dict):
            raise ValueError(
                "GitHub returned invalid pull request revision metadata."
            )

        head_sha = head.get("sha")
        base_sha = base.get("sha")

        sha_pattern = r"[0-9a-fA-F]{40}"

        if (
            not isinstance(head_sha, str)
            or not re.fullmatch(sha_pattern, head_sha)
            or not isinstance(base_sha, str)
            or not re.fullmatch(sha_pattern, base_sha)
        ):
            raise ValueError(
                "GitHub returned invalid pull request revision SHAs."
            )

        return {
            "head_sha": head_sha,
            "base_sha": base_sha,
        }

    @staticmethod
    async def create_pull_request_review(
        access_token: str,
        owner: str,
        repo: str,
        pull_number: int,
        review: dict,
    ) -> dict:
        """Submit a review to a GitHub pull request."""

        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("Repository owner is required.")

        if not isinstance(repo, str) or not repo.strip():
            raise ValueError("Repository name is required.")

        if (
            not isinstance(pull_number, int)
            or isinstance(pull_number, bool)
            or pull_number <= 0
        ):
            raise ValueError("Pull request number must be positive.")

        if not isinstance(review, dict):
            raise ValueError("Review payload must be an object.")

        from app.schemas.github_review import GitHubReviewRequest

        validated_review = GitHubReviewRequest.model_validate(review)

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        url = GitHubOAuthService.PULL_REQUEST_REVIEWS_URL.format(
            owner=owner.strip(),
            repo=repo.strip(),
            pull_number=pull_number,
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                url,
                headers=headers,
                json=validated_review.model_dump(
                    exclude_none=True,
                ),
            )

            response.raise_for_status()
            data = response.json()

        if not isinstance(data, dict):
            raise ValueError(
                "GitHub returned an invalid review response."
            )

        review_id = data.get("id")
        html_url = data.get("html_url")
        state = data.get("state")

        allowed_states = {
            "PENDING",
            "COMMENTED",
            "APPROVED",
            "CHANGES_REQUESTED",
        }

        if (
            not isinstance(review_id, int)
            or isinstance(review_id, bool)
            or review_id <= 0
            or not isinstance(html_url, str)
            or not html_url.startswith("https://github.com/")
            or state not in allowed_states
        ):
            raise ValueError(
                "GitHub returned invalid review metadata."
            )

        return {
            "id": review_id,
            "html_url": html_url,
            "state": state,
        }

    @staticmethod
    async def create_pull_request_comment(
        access_token: str,
        owner: str,
        repo: str,
        issue_number: int,
        body: str,
    ) -> dict:
        """Create a comment in a GitHub pull request conversation."""

        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("Repository owner is required.")

        if not isinstance(repo, str) or not repo.strip():
            raise ValueError("Repository name is required.")

        if (
            not isinstance(issue_number, int)
            or isinstance(issue_number, bool)
            or issue_number <= 0
        ):
            raise ValueError("Issue number must be positive.")

        if not isinstance(body, str) or not body.strip():
            raise ValueError("Comment body is required.")

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        url = GitHubOAuthService.ISSUE_COMMENTS_URL.format(
            owner=owner.strip(),
            repo=repo.strip(),
            issue_number=issue_number,
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                url,
                headers=headers,
                json={"body": body},
            )

            response.raise_for_status()
            data = response.json()

        if not isinstance(data, dict):
            raise ValueError("GitHub returned an invalid comment response.")

        comment_id = data.get("id")
        html_url = data.get("html_url")

        if (
            not isinstance(comment_id, int)
            or isinstance(comment_id, bool)
            or comment_id <= 0
            or not isinstance(html_url, str)
            or not html_url.startswith("https://github.com/")
        ):
            raise ValueError("GitHub returned invalid comment metadata.")

        return {
            "id": comment_id,
            "html_url": html_url,
        }

    @staticmethod
    async def update_pull_request_comment(
        access_token: str,
        owner: str,
        repo: str,
        comment_id: int,
        body: str,
    ) -> dict:
        """Update an existing GitHub pull request conversation comment."""

        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("Repository owner is required.")

        if not isinstance(repo, str) or not repo.strip():
            raise ValueError("Repository name is required.")

        if (
            not isinstance(comment_id, int)
            or isinstance(comment_id, bool)
            or comment_id <= 0
        ):
            raise ValueError("Comment ID must be positive.")

        if not isinstance(body, str) or not body.strip():
            raise ValueError("Comment body is required.")

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        url = GitHubOAuthService.ISSUE_COMMENT_URL.format(
            owner=owner.strip(),
            repo=repo.strip(),
            comment_id=comment_id,
        )

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.patch(
                url,
                headers=headers,
                json={"body": body},
            )

            response.raise_for_status()
            data = response.json()

        if not isinstance(data, dict):
            raise ValueError("GitHub returned an invalid comment response.")

        returned_id = data.get("id")
        html_url = data.get("html_url")

        if (
            not isinstance(returned_id, int)
            or isinstance(returned_id, bool)
            or returned_id != comment_id
            or not isinstance(html_url, str)
            or not html_url.startswith("https://github.com/")
        ):
            raise ValueError("GitHub returned invalid comment metadata.")

        return {
            "id": returned_id,
            "html_url": html_url,
        }

    @staticmethod
    async def create_commit_status(
        access_token: str,
        owner: str,
        repo: str,
        sha: str,
        state: str,
        description: str,
        context: str = "codeguardian/ai-review",
        target_url: str | None = None,
    ) -> dict:
        """Publish a commit status to GitHub."""

        if not isinstance(owner, str) or not owner.strip():
            raise ValueError("Repository owner is required.")

        if not isinstance(repo, str) or not repo.strip():
            raise ValueError("Repository name is required.")

        if (
            not isinstance(sha, str)
            or not re.fullmatch(r"[0-9a-fA-F]{40}", sha)
        ):
            raise ValueError("Invalid commit SHA.")

        if state not in {"error", "failure", "pending", "success"}:
            raise ValueError("Invalid commit status state.")

        if (
            not isinstance(description, str)
            or not description.strip()
            or len(description) > 140
        ):
            raise ValueError("Invalid commit status description.")

        if (
            not isinstance(context, str)
            or not context.strip()
            or len(context) > 100
        ):
            raise ValueError("Invalid commit status context.")

        if target_url is not None:
            if (
                not isinstance(target_url, str)
                or not target_url.startswith("https://")
            ):
                raise ValueError("Target URL must use HTTPS.")

        headers = {
            "Authorization": f"Bearer {access_token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

        url = GitHubOAuthService.COMMIT_STATUSES_URL.format(
            owner=owner.strip(),
            repo=repo.strip(),
            sha=sha,
        )

        payload = {
            "state": state,
            "description": description.strip(),
            "context": context.strip(),
        }

        if target_url is not None:
            payload["target_url"] = target_url

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                url,
                headers=headers,
                json=payload,
            )

            response.raise_for_status()
            data = response.json()

        if not isinstance(data, dict):
            raise ValueError(
                "GitHub returned an invalid commit status response."
            )

        status_id = data.get("id")
        returned_state = data.get("state")
        returned_context = data.get("context")
        returned_url = data.get("url")

        if (
            not isinstance(status_id, int)
            or isinstance(status_id, bool)
            or status_id <= 0
            or returned_state != state
            or returned_context != context.strip()
            or not isinstance(returned_url, str)
            or not returned_url.startswith("https://api.github.com/")
        ):
            raise ValueError(
                "GitHub returned invalid commit status metadata."
            )

        return {
            "id": status_id,
            "state": returned_state,
            "context": returned_context,
            "url": returned_url,
        }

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
