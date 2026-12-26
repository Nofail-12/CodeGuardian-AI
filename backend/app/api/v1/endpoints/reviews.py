
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.repositories.code_review_repository import CodeReviewRepository
from app.repositories.generated_test_repository import (
    GeneratedTestRepository,
)
from app.repositories.github_oauth_connection_repository import (
    GitHubOAuthConnectionRepository,
)
from app.repositories.test_run_repository import TestRunRepository
from app.schemas.generated_test import GeneratedTestResponse
from app.schemas.review import CodeReviewResponse
from app.schemas.test_run import TestRunResponse
from app.services.ai_review_service import (
    AIReviewAccessError,
    AIReviewService,
    AIReviewServiceError,
)
from app.services.ai_test_generation_service import (
    AITestGenerationAccessError,
    AITestGenerationService,
    AITestGenerationServiceError,
    AITestGenerationValidationError,
)
from app.services.gemini_provider import GeminiProviderError
from app.services.test_execution_service import (
    TestExecutionAccessError,
    TestExecutionService,
    TestExecutionServiceError,
    TestExecutionValidationError,
)

from app.schemas.test_analytics import TestAnalyticsResponse
from app.services.test_analytics_service import (
    TestAnalyticsAccessError,
    TestAnalyticsService,
    TestAnalyticsServiceError,
    TestAnalyticsValidationError,
)

from app.schemas.github_commit_status import (
    GitHubCommitStatusPublicationResponse,
)
from app.services.github_commit_status_publishing_service import (
    GitHubCommitStatusPublishingAccessError,
    GitHubCommitStatusPublishingService,
    GitHubCommitStatusPublishingServiceError,
    GitHubCommitStatusPublishingValidationError,
)


router = APIRouter(tags=["Code Reviews"])


@router.post(
    "/pull-requests/{pull_request_id}/review",
    response_model=CodeReviewResponse,
    status_code=201,
)
async def review_pull_request(
    pull_request_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Run an AI code review for an authenticated user's pull request."""

    try:
        return await AIReviewService(db).review_pull_request(
            user_id=current_user.id,
            pull_request_id=pull_request_id,
        )
    except AIReviewAccessError as exc:
        raise HTTPException(
            status_code=404,
            detail="Pull request not found or access denied.",
        ) from exc
    except AIReviewServiceError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc
    except GeminiProviderError as exc:
        raise HTTPException(
            status_code=502,
            detail="The AI review provider is temporarily unavailable.",
        ) from exc


@router.get(
    "/reviews/{review_id}",
    response_model=CodeReviewResponse,
)
def get_review(
    review_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve a code review belonging to the authenticated user."""

    connection = GitHubOAuthConnectionRepository(
        db
    ).get_by_user_id(current_user.id)

    if connection is None:
        raise HTTPException(
            status_code=404,
            detail="Review not found.",
        )

    review = CodeReviewRepository(
        db
    ).get_by_id_and_connection_id(
        review_id=review_id,
        connection_id=connection.id,
    )

    if review is None:
        raise HTTPException(
            status_code=404,
            detail="Review not found.",
        )

    return review

@router.get(
    "/reviews",
    response_model=list[CodeReviewResponse],
)
def get_review_history(
    limit: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve review history for the authenticated user."""

    connection = GitHubOAuthConnectionRepository(
        db
    ).get_by_user_id(current_user.id)

    if connection is None:
        raise HTTPException(
            status_code=404,
            detail="Review history not found.",
        )

    return CodeReviewRepository(
        db
    ).get_by_connection_id(
        connection_id=connection.id,
        limit=limit,
    )

@router.post(
    "/reviews/{review_id}/generate-tests",
    response_model=list[GeneratedTestResponse],
    status_code=201,
)
async def generate_tests(
    review_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate and persist unit tests for an owned code review."""

    try:
        result = await AITestGenerationService(db).generate_tests(
            user_id=current_user.id,
            review_id=review_id,
        )
        return result.generated_tests

    except AITestGenerationAccessError as exc:
        raise HTTPException(
            status_code=404,
            detail="Code review not found or access denied.",
        ) from exc

    except AITestGenerationValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail="Generated tests failed safety validation.",
        ) from exc

    except AITestGenerationServiceError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except GeminiProviderError as exc:
        raise HTTPException(
            status_code=502,
            detail="The AI test generation provider is temporarily unavailable.",
        ) from exc

@router.get(
    "/reviews/{review_id}/generated-tests",
    response_model=list[GeneratedTestResponse],
)
def get_generated_tests(
    review_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve generated tests belonging to an owned code review."""

    connection = GitHubOAuthConnectionRepository(
        db
    ).get_by_user_id(current_user.id)

    if connection is None:
        raise HTTPException(
            status_code=404,
            detail="Code review not found.",
        )

    review = CodeReviewRepository(
        db
    ).get_by_id_and_connection_id(
        review_id=review_id,
        connection_id=connection.id,
    )

    if review is None:
        raise HTTPException(
            status_code=404,
            detail="Code review not found.",
        )

    return GeneratedTestRepository(
        db
    ).get_by_code_review_id(review.id)


@router.post(
    "/reviews/{review_id}/execute-tests",
    response_model=TestRunResponse,
    status_code=201,
)
async def execute_tests(
    review_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Execute generated tests for an owned code review."""

    try:
        return await TestExecutionService(db).execute_tests(
            user_id=current_user.id,
            review_id=review_id,
        )

    except TestExecutionAccessError as exc:
        raise HTTPException(
            status_code=404,
            detail="Code review not found or access denied.",
        ) from exc

    except TestExecutionValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail="Generated tests failed safety validation.",
        ) from exc

    except TestExecutionServiceError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc


@router.get(
    "/reviews/{review_id}/test-runs",
    response_model=list[TestRunResponse],
)
def get_test_runs(
    review_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve execution history for an owned code review."""

    connection = GitHubOAuthConnectionRepository(
        db
    ).get_by_user_id(current_user.id)

    if connection is None:
        raise HTTPException(
            status_code=404,
            detail="Code review not found.",
        )

    review = CodeReviewRepository(
        db
    ).get_by_id_and_connection_id(
        review_id=review_id,
        connection_id=connection.id,
    )

    if review is None:
        raise HTTPException(
            status_code=404,
            detail="Code review not found.",
        )

    return TestRunRepository(
        db
    ).get_by_code_review_id(review.id)


@router.get(
    "/reviews/{review_id}/analytics",
    response_model=TestAnalyticsResponse,
)
def get_test_analytics(
    review_id: UUID,
    limit: int = Query(default=30, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieve test execution analytics for an owned code review."""

    try:
        return TestAnalyticsService(db).get_analytics(
            user_id=current_user.id,
            review_id=review_id,
            limit=limit,
        )

    except TestAnalyticsAccessError as exc:
        raise HTTPException(
            status_code=404,
            detail="Code review not found or access denied.",
        ) from exc

    except TestAnalyticsValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except TestAnalyticsServiceError as exc:
        raise HTTPException(
            status_code=500,
            detail="Unable to calculate test execution analytics.",
        ) from exc


@router.post(
    "/reviews/{review_id}/publish-status",
    response_model=GitHubCommitStatusPublicationResponse,
)
async def publish_commit_status(
    review_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Publish an AI review outcome to GitHub commit statuses."""

    try:
        return await GitHubCommitStatusPublishingService(
            db
        ).publish_status(
            user_id=current_user.id,
            review_id=review_id,
        )

    except GitHubCommitStatusPublishingAccessError as exc:
        raise HTTPException(
            status_code=404,
            detail="Code review not found or access denied.",
        ) from exc

    except GitHubCommitStatusPublishingValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    except GitHubCommitStatusPublishingServiceError as exc:
        raise HTTPException(
            status_code=502,
            detail="GitHub commit status publication outcome is uncertain.",
        ) from exc
