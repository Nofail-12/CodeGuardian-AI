
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.github_token_encryption import decrypt_github_token
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)
from app.repositories.repository_repository import RepositoryRepository
from app.services.github_oauth_service import GitHubOAuthService


class RepositorySyncService:
    """Synchronize GitHub repositories with the local database."""

    def __init__(self, db: Session):
        self.db = db
        self.connection_repository = GitHubOAuthConnectionRepository(db)
        self.repository_repository = RepositoryRepository(db)

    def get_user_repositories(self, user_id: UUID) -> list:
        """Return repositories belonging to the user's GitHub connection."""

        connection = self.connection_repository.get_by_user_id(
            user_id
        )

        if connection is None:
            raise ValueError(
                "GitHub OAuth connection not found."
            )

        return self.repository_repository.get_by_oauth_connection_id(
            connection.id
        )

    async def sync_user_repositories(self, user_id: UUID) -> list:
        """Fetch and synchronize repositories for a connected user."""

        try:
            # 1. Find the user's GitHub OAuth connection.
            connection = self.connection_repository.get_by_user_id(
                user_id
            )

            if connection is None:
                raise ValueError(
                    "GitHub OAuth connection not found."
                )

            # 2. Decrypt the stored GitHub access token.
            github_token = decrypt_github_token(
                connection.encrypted_access_token
            )

            # 3. Fetch repositories from GitHub.
            github_repositories = (
                await GitHubOAuthService.get_user_repositories(
                    github_token
                )
            )

            synced_repositories = []

            # 4. Insert new repositories or update existing ones.
            for github_repo in github_repositories:
                github_repo_id = github_repo.get("id")
                full_name = github_repo.get("full_name")

                if (
                    not isinstance(github_repo_id, int)
                    or isinstance(github_repo_id, bool)
                    or not isinstance(full_name, str)
                    or not full_name.strip()
                ):
                    raise ValueError(
                        "GitHub returned invalid repository data."
                    )

                default_branch = (
                    github_repo.get("default_branch") or "main"
                )
                is_private = github_repo.get("private", False)

                if not isinstance(default_branch, str) or not isinstance(
                    is_private, bool
                ):
                    raise ValueError(
                        "GitHub returned invalid repository data."
                    )

                existing_repository = (
                    self.repository_repository.get_by_github_id(
                        github_repo_id
                    )
                )

                if existing_repository:
                    if (
                        existing_repository.github_oauth_connection_id
                        != connection.id
                    ):
                        raise ValueError(
                            "Repository is already associated with "
                            "another connection."
                        )

                    repository = self.repository_repository.update(
                        repository=existing_repository,
                        full_name=full_name,
                        default_branch=default_branch,
                        is_private=is_private,
                        connection_id=connection.id,
                    )
                else:
                    repository = self.repository_repository.create(
                        github_repo_id=github_repo_id,
                        full_name=full_name,
                        default_branch=default_branch,
                        is_private=is_private,
                        connection_id=connection.id,
                    )

                synced_repositories.append(repository)

            # 5. Commit all repository changes together.
            self.db.commit()

            return synced_repositories

        except Exception:
            self.db.rollback()
            raise
