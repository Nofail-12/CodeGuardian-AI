
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.services.pull_request_sync_service import PullRequestSyncService


router = APIRouter(
    prefix="/pull-requests",
    tags=["Pull Requests"],
)


@router.post("/sync")
async def sync_pull_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Synchronize pull requests for the authenticated user's repositories."""

    try:
        pull_requests = await PullRequestSyncService(
            db
        ).sync_user_pull_requests(current_user.id)

        return {
            "message": "Pull requests synchronized successfully.",
            "total": len(pull_requests),
            "pull_requests": [
                {
                    "id": str(pull_request.id),
                    "github_pr_id": pull_request.github_pr_id,
                    "pr_number": pull_request.pr_number,
                    "title": pull_request.title,
                    "state": pull_request.state,
                    "head_sha": pull_request.head_sha,
                    "base_sha": pull_request.base_sha,
                    "repository_id": str(pull_request.repository_id),
                }
                for pull_request in pull_requests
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
            detail="Unable to synchronize GitHub pull requests.",
        ) from exc
