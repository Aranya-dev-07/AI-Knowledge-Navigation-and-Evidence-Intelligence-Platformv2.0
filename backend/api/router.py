"""Central API router.

Aggregates and registers all versioned route modules for the TrustLens
AI backend. This module contains no business logic — it is purely
responsible for composing the application's API surface.
"""

from fastapi import APIRouter

from api.routes import auth_router, research_router, verification_router

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth_router)
api_router.include_router(research_router)
api_router.include_router(verification_router)