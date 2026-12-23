
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.repository import Repository


class RepositoryRepository:
    """Database operations for GitHub repositories."""

    def __init__(self, db: Session):
        self.db = db

    def get_by_github_id(
        self,
        github_repo_id: int,
    ) -> Repository | None:
        return (
            self.db.query(Repository)
            .filter(Repository.github_repo_id == github_repo_id)
            .first()
        )

    def get_by_oauth_connection_id(
        self,
        connection_id: UUID,
    ) -> list[Repository]:
        return (
            self.db.query(Repository)
            .filter(
                Repository.github_oauth_connection_id == connection_id
            )
            .all()
        )

    def create(
        self,
        github_repo_id: int,
        full_name: str,
        default_branch: str,
        is_private: bool,
        connection_id: UUID,
    ) -> Repository:
        repository = Repository(
            github_repo_id=github_repo_id,
            full_name=full_name,
            default_branch=default_branch,
            is_private=is_private,
            github_oauth_connection_id=connection_id,
        )

        self.db.add(repository)
        self.db.flush()

        return repository

    def update(
        self,
        repository: Repository,
        full_name: str,
        default_branch: str,
        is_private: bool,
        connection_id: UUID,
    ) -> Repository:
        repository.full_name = full_name
        repository.default_branch = default_branch
        repository.is_private = is_private
        repository.github_oauth_connection_id = connection_id

        self.db.flush()

        return repository
