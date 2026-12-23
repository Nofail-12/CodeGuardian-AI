
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.github_token_encryption import encrypt_github_token
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)


class GitHubOAuthConnectionService:
    """Business logic for GitHub OAuth connections."""

    def __init__(self, db: Session):
        self.db = db
        self.repository = GitHubOAuthConnectionRepository(db)

    def save_connection(
        self,
        user_id: UUID,
        access_token: str,
        scopes: str | None = None,
        token_type: str = "bearer",
    ):
        """Create or update an encrypted GitHub OAuth connection."""

        if not access_token:
            raise ValueError("GitHub access token cannot be empty.")

        try:
            encrypted_token = encrypt_github_token(access_token)

            connection = self.repository.get_by_user_id(user_id)

            if connection:
                connection = self.repository.update(
                    connection=connection,
                    encrypted_access_token=encrypted_token,
                    scopes=scopes,
                    token_type=token_type,
                )
            else:
                connection = self.repository.create(
                    user_id=user_id,
                    encrypted_access_token=encrypted_token,
                    scopes=scopes,
                    token_type=token_type,
                )

            self.db.commit()
            self.db.refresh(connection)

            return connection

        except Exception:
            self.db.rollback()
            raise
