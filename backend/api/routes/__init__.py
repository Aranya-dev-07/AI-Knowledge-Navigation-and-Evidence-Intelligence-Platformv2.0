"""Routes package for TrustLens AI.

Exposes the individual feature routers so they can be registered by the
central API router.
"""

from api.routes.auth import router as auth_router
from api.routes.research import router as research_router
from api.routes.verification import router as verification_router

__all__ = ["auth_router", "research_router", "verification_router"]