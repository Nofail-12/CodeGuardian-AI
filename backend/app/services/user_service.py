
import uuid

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User
from app.repositories.user_repository import UserRepository


class UserService:
    """
    Handles business logic for user operations.
    """

    def __init__(self, db: Session):
        self.db = db
        self.user_repository = UserRepository(db)

    def get_user(self, user_id: uuid.UUID) -> User | None:
        return self.user_repository.get_by_id(user_id)

    def get_user_by_github_id(
        self,
        github_user_id: int,
    ) -> User | None:
        return self.user_repository.get_by_github_id(
            github_user_id
        )

    def get_all_users(self) -> list[User]:
        return self.user_repository.get_all()

    def create_user(
        self,
        github_user_id: int,
        github_username: str,
        email: str | None = None,
        avatar_url: str | None = None,
    ) -> User:
        try:
            user = self.user_repository.create(
                github_user_id=github_user_id,
                github_username=github_username,
                email=email,
                avatar_url=avatar_url,
            )

            self.db.commit()
            self.db.refresh(user)

            return user

        except IntegrityError as exc:
            self.db.rollback()

            raise ValueError(
                "A user with this GitHub ID or email already exists."
            ) from exc

        except Exception:
            self.db.rollback()
            raise

    def update_user(
        self,
        user: User,
        **updates,
    ) -> User:
        try:
            updated_user = self.user_repository.update(
                user,
                **updates,
            )

            self.db.commit()
            self.db.refresh(updated_user)

            return updated_user

        except Exception:
            self.db.rollback()
            raise

    def delete_user(self, user: User) -> None:
        try:
            self.user_repository.delete(user)
            self.db.commit()

        except Exception:
            self.db.rollback()
            raise
