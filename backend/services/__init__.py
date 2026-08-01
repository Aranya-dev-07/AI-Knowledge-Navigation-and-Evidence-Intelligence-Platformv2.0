"""Services package for TrustLens AI.

Exposes the service-layer modules that implement business logic for
the backend, decoupled from the API route layer.
"""

from services import research_service

__all__ = ["research_service"]