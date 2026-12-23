
import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.user import User


class UserRepository:
    """
    Handles database operations for users.
    """

    def __init__(self, db: Session):
        self.db = db

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        statement = select(User).where(User.id == user_id)

        return self.db.scalar(statement)

    def get_by_github_id(self, github_user_id: int) -> User | None:
        statement = select(User).where(
            User.github_user_id == github_user_id
        )

        return self.db.scalar(statement)

    def get_by_username(self, username: str) -> User | None:
        statement = select(User).where(
            User.github_username == username
        )

        return self.db.scalar(statement)

    def get_all(self) -> list[User]:
        statement = select(User).order_by(User.created_at.desc())

        return list(self.db.scalars(statement).all())

    def create(
        self,
        github_user_id: int,
        github_username: str,
        email: str | None = None,
        avatar_url: str | None = None,
    ) -> User:
        user = User(
            github_user_id=github_user_id,
            github_username=github_username,
            email=email,
            avatar_url=avatar_url,
        )

        self.db.add(user)
        self.db.flush()

        return user

    def update(
        self,
        user: User,
        **updates,
    ) -> User:
        allowed_fields = {
            "github_username",
            "email",
            "avatar_url",
        }

        for field, value in updates.items():
            if field not in allowed_fields:
                raise ValueError(f"Field cannot be updated: {field}")

            setattr(user, field, value)

        self.db.flush()

        return user

    def delete(self, user: User) -> None:
        self.db.delete(user)
        self.db.flush()
