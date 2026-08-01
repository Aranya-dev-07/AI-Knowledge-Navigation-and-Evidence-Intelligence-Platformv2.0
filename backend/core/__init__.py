"""Core package for TrustLens AI.

Exposes shared configuration, security utilities, and system
infrastructure used throughout the backend.
"""

from core.config import Settings, get_settings, settings
from core.security import (
    TokenError,
    TokenPayload,
    TokenType,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_token_payload,
    hash_password,
    oauth2_scheme,
    verify_password,
)
from core.system import (
    AuthenticationError,
    AuthorizationError,
    ConflictError,
    EngineProcessingError,
    ExternalServiceError,
    NotFoundError,
    TrustLensError,
    ValidationFailedError,
    configure_logging,
    error_response,
    get_health_status,
    get_logger,
    get_uptime_seconds,
    logger,
    on_shutdown,
    on_startup,
    success_response,
)

__all__ = [
    # config
    "Settings",
    "get_settings",
    "settings",
    # security
    "TokenError",
    "TokenPayload",
    "TokenType",
    "create_access_token",
    "create_refresh_token",
    "decode_token",
    "get_token_payload",
    "hash_password",
    "oauth2_scheme",
    "verify_password",
    # system
    "AuthenticationError",
    "AuthorizationError",
    "ConflictError",
    "EngineProcessingError",
    "ExternalServiceError",
    "NotFoundError",
    "TrustLensError",
    "ValidationFailedError",
    "configure_logging",
    "error_response",
    "get_health_status",
    "get_logger",
    "get_uptime_seconds",
    "logger",
    "on_shutdown",
    "on_startup",
    "success_response",
]