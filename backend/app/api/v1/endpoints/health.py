from fastapi import APIRouter

router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check():
    """
    Check whether the CodeGuardian API is running.
    """
    return {
        "status": "healthy",
        "application": "CodeGuardian AI",
        "message": "API is running successfully"
    }