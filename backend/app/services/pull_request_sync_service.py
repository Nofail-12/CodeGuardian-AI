
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.github_token_encryption import decrypt_github_token
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)
from app.repositories.pull_request_repository import PullRequestRepository
from app.repositories.repository_repository import RepositoryRepository
from app.services.github_oauth_service import GitHubOAuthService


class PullRequestSyncService:
    """Synchronize GitHub pull requests with the local database."""

    def __init__(self, db: Session):
        self.db = db
        self.connection_repository = GitHubOAuthConnectionRepository(db)
        self.repository_repository = RepositoryRepository(db)
        self.pull_request_repository = PullRequestRepository(db)

    def get_user_pull_requests(self, user_id: UUID) -> list:
        """Return pull requests belonging to the user's repositories."""

        connection = self.connection_repository.get_by_user_id(
            user_id
        )

        if connection is None:
            raise ValueError(
                "GitHub OAuth connection not found."
            )

        repositories = (
            self.repository_repository.get_by_oauth_connection_id(
                connection.id
            )
        )

        pull_requests = []

        for repository in repositories:
            repository_pull_requests = (
                self.pull_request_repository.get_by_repository_id(
                    repository.id
                )
            )

            pull_requests.extend(repository_pull_requests)

        return pull_requests

    async def sync_user_pull_requests(
        self,
        user_id: UUID,
    ) -> list:
        """Fetch and synchronize pull requests for a connected user."""

        try:
            connection = self.connection_repository.get_by_user_id(
                user_id
            )

            if connection is None:
                raise ValueError(
                    "GitHub OAuth connection not found."
                )

            github_token = decrypt_github_token(
                connection.encrypted_access_token
            )

            repositories = (
                self.repository_repository.get_by_oauth_connection_id(
                    connection.id
                )
            )

            synced_pull_requests = []

            for repository in repositories:
                parts = repository.full_name.split("/", 1)

                if len(parts) != 2 or not all(parts):
                    raise ValueError(
                        "Stored repository name is invalid."
                    )

                owner, repo_name = parts

                github_pull_requests = (
                    await GitHubOAuthService.get_repository_pull_requests(
                        access_token=github_token,
                        owner=owner,
                        repo=repo_name,
                    )
                )

                for github_pr in github_pull_requests:
                    github_pr_id = github_pr.get("id")
                    pr_number = github_pr.get("number")
                    title = github_pr.get("title")
                    github_state = github_pr.get("state")
                    merged_at = github_pr.get("merged_at")
                    head = github_pr.get("head")
                    base = github_pr.get("base")

                    if (
                        not isinstance(github_pr_id, int)
                        or isinstance(github_pr_id, bool)
                        or not isinstance(pr_number, int)
                        or isinstance(pr_number, bool)
                        or pr_number <= 0
                        or not isinstance(title, str)
                        or not title.strip()
                        or github_state not in ("open", "closed")
                        or not isinstance(head, dict)
                        or not isinstance(base, dict)
                    ):
                        raise ValueError(
                            "GitHub returned invalid pull request data."
                        )

                    head_sha = head.get("sha")
                    base_sha = base.get("sha")

                    if (
                        not isinstance(head_sha, str)
                        or not head_sha.strip()
                        or not isinstance(base_sha, str)
                        or not base_sha.strip()
                    ):
                        raise ValueError(
                            "GitHub returned invalid pull request commit data."
                        )

                    state = (
                        "merged"
                        if merged_at is not None
                        else github_state
                    )

                    existing_pull_request = (
                        self.pull_request_repository.get_by_github_id(
                            github_pr_id
                        )
                    )

                    if existing_pull_request:
                        if (
                            existing_pull_request.repository_id
                            != repository.id
                        ):
                            raise ValueError(
                                "Pull request is already associated "
                                "with another repository."
                            )

                        pull_request = (
                            self.pull_request_repository.update(
                                pull_request=existing_pull_request,
                                title=title,
                                state=state,
                                head_sha=head_sha,
                                base_sha=base_sha,
                            )
                        )
                    else:
                        pull_request = (
                            self.pull_request_repository.create(
                                github_pr_id=github_pr_id,
                                pr_number=pr_number,
                                title=title,
                                state=state,
                                head_sha=head_sha,
                                base_sha=base_sha,
                                repository_id=repository.id,
                            )
                        )

                    synced_pull_requests.append(pull_request)

            self.db.commit()

            return synced_pull_requests

        except Exception:
            self.db.rollback()
            raise
