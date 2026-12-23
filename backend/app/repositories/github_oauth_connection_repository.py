
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.github_oauth_connection import GitHubOAuthConnection


class GitHubOAuthConnectionRepository:
    """Database operations for GitHub OAuth connections."""

    def __init__(self, db: Session):
        self.db = db

    def get_by_user_id(
        self,
        user_id: UUID,
    ) -> GitHubOAuthConnection | None:
        return (
            self.db.query(GitHubOAuthConnection)
            .filter(GitHubOAuthConnection.user_id == user_id)
            .first()
        )

    def create(
        self,
        user_id: UUID,
        encrypted_access_token: str,
        scopes: str | None = None,
        token_type: str = "bearer",
    ) -> GitHubOAuthConnection:
        connection = GitHubOAuthConnection(
            user_id=user_id,
            encrypted_access_token=encrypted_access_token,
            scopes=scopes,
            token_type=token_type,
        )

        self.db.add(connection)
        self.db.flush()

        return connection

    def update(
        self,
        connection: GitHubOAuthConnection,
        encrypted_access_token: str,
        scopes: str | None = None,
        token_type: str = "bearer",
    ) -> GitHubOAuthConnection:
        connection.encrypted_access_token = encrypted_access_token
        connection.scopes = scopes
        connection.token_type = token_type

        self.db.flush()

        return connection
