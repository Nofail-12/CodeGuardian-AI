
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.services.repository_sync_service import RepositorySyncService


router = APIRouter(
    prefix="/repositories",
    tags=["Repositories"],
)

@router.get("")
def get_repositories(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return repositories belonging to the authenticated user."""

    try:
        repositories = RepositorySyncService(
            db
        ).get_user_repositories(current_user.id)

        return {
            "total": len(repositories),
            "repositories": [
                {
                    "id": str(repository.id),
                    "github_repo_id": repository.github_repo_id,
                    "full_name": repository.full_name,
                    "default_branch": repository.default_branch,
                    "is_private": repository.is_private,
                }
                for repository in repositories
            ],
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

@router.post("/sync")
async def sync_repositories(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Synchronize the authenticated user's GitHub repositories."""

    try:
        repositories = await RepositorySyncService(
            db
        ).sync_user_repositories(current_user.id)

        return {
            "message": "Repositories synchronized successfully.",
            "total": len(repositories),
            "repositories": [
                {
                    "id": str(repository.id),
                    "github_repo_id": repository.github_repo_id,
                    "full_name": repository.full_name,
                    "default_branch": repository.default_branch,
                    "is_private": repository.is_private,
                }
                for repository in repositories
            ],
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to synchronize GitHub repositories.",
        ) from exc
