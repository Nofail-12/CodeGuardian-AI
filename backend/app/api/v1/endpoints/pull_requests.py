
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from uuid import UUID

from app.services.pull_request_diff_service import PullRequestDiffService

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.services.pull_request_sync_service import PullRequestSyncService


router = APIRouter(
    prefix="/pull-requests",
    tags=["Pull Requests"],
)

@router.get("")
def get_pull_requests(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return pull requests belonging to the authenticated user."""

    try:
        pull_requests = PullRequestSyncService(
            db
        ).get_user_pull_requests(current_user.id)

        return {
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
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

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


@router.get("/{pull_request_id}/diff")
async def get_pull_request_diff(
    pull_request_id: UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve changed files for an authenticated user's pull request."""

    try:
        return await PullRequestDiffService(
            db
        ).get_pull_request_diff(
            user_id=current_user.id,
            pull_request_id=pull_request_id,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Unable to retrieve pull request diff.",
        ) from exc
