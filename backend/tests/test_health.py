
from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, HTTPException

from app.core.database import get_db


router = APIRouter(tags=["Health"])


@router.get("/health")
async def health_check():
    """
    Check whether the CodeGuardian API is running.
    """
    return {
        "status": "healthy",
        "application": "CodeGuardian AI",
        "message": "API is running successfully",
    }


@router.get("/health/database")
def database_health_check(
    db: Session = Depends(get_db),
):
    """
    Check whether the database connection is working.
    """
    try:
        db.execute(text("SELECT 1"))

        return {
            "status": "healthy",
            "database": "connected",
        }

    except Exception:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "database": "disconnected",
            },
        )