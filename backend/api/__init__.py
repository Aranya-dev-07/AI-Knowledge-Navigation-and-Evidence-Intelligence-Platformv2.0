"""API package for TrustLens AI.

Exposes the central, versioned API router used by the main FastAPI
application.
"""

from api.router import api_router

__all__ = ["api_router"]