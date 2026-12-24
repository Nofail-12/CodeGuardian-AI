
from fastapi import APIRouter

from app.api.v1.endpoints import (
    auth,
    health,
    repositories,
    pull_requests,
    reviews,
)


api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(repositories.router)
api_router.include_router(pull_requests.router)
api_router.include_router(reviews.router)
