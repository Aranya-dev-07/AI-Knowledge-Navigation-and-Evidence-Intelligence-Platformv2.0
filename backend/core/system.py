"""Shared system infrastructure for the TrustLens AI backend.

Provides centralized logging configuration, common exception base
classes, global application constants, standardized API response
helpers, and startup/shutdown and health-check utilities used across
the application.
"""

import logging
import os
import time
from datetime import datetime, timezone
from logging.handlers import RotatingFileHandler
from typing import Any

from core.config import settings

# ----------------------------------------------------------------------
# Global application constants
# ----------------------------------------------------------------------

APP_START_TIME: float = time.monotonic()

DATE_FORMAT: str = "%Y-%m-%d %H:%M:%S"
LOG_FORMAT: str = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"

DEFAULT_PAGE_LIMIT: int = 20
MAX_PAGE_LIMIT: int = 100

SUPPORTED_LANGUAGES: tuple[str, ...] = ("en",)


# ----------------------------------------------------------------------
# Logging configuration
# ----------------------------------------------------------------------


def _build_file_handler(filename: str, level: int) -> RotatingFileHandler:
    """Create a rotating file handler for a given log file.

    Args:
        filename: Name of the log file, relative to ``settings.LOG_DIR``.
        level: Minimum log level this handler should capture.

    Returns:
        RotatingFileHandler: A configured, rotating file handler.
    """
    os.makedirs(settings.LOG_DIR, exist_ok=True)
    path = os.path.join(settings.LOG_DIR, filename)

    handler = RotatingFileHandler(
        path,
        maxBytes=settings.LOG_ROTATION_SIZE_MB * 1024 * 1024,
        backupCount=settings.LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    handler.setLevel(level)
    handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT))
    return handler


def configure_logging() -> None:
    """Configure the application's root and named loggers.

    Sets up three rotating log files (API, error, and engine logs) plus
    a console handler, and attaches them to the appropriate loggers.
    Safe to call multiple times — existing handlers are cleared first
    to avoid duplicate log entries.
    """
    root_logger = logging.getLogger()
    root_logger.setLevel(settings.LOG_LEVEL)
    root_logger.handlers.clear()

    console_handler = logging.StreamHandler()
    console_handler.setLevel(settings.LOG_LEVEL)
    console_handler.setFormatter(logging.Formatter(LOG_FORMAT, datefmt=DATE_FORMAT))
    root_logger.addHandler(console_handler)

    error_handler = _build_file_handler(settings.LOG_FILE_ERROR, logging.ERROR)
    root_logger.addHandler(error_handler)

    api_logger = logging.getLogger("trustlens.api")
    api_logger.setLevel(settings.LOG_LEVEL)
    api_logger.handlers.clear()
    api_logger.addHandler(_build_file_handler(settings.LOG_FILE_API, logging.INFO))
    api_logger.propagate = True

    engine_logger = logging.getLogger("trustlens.engine")
    engine_logger.setLevel(settings.LOG_LEVEL)
    engine_logger.handlers.clear()
    engine_logger.addHandler(_build_file_handler(settings.LOG_FILE_ENGINE, logging.INFO))
    engine_logger.propagate = True


def get_logger(name: str) -> logging.Logger:
    """Retrieve a namespaced logger for a given module or component.

    Args:
        name: Logical name for the logger, typically ``__name__`` or a
            component name such as ``"trustlens.engine.content"``.

    Returns:
        logging.Logger: The configured logger instance.
    """
    return logging.getLogger(name)


logger = get_logger("trustlens.system")


# ----------------------------------------------------------------------
# Custom exception classes
# ----------------------------------------------------------------------


class TrustLensError(Exception):
    """Base class for all application-specific exceptions.

    Attributes:
        message: Human-readable description of the error.
        details: Optional structured context about the error.
    """

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        """Initialize the exception.

        Args:
            message: Human-readable description of the error.
            details: Optional structured context about the error.
        """
        super().__init__(message)
        self.message = message
        self.details = details or {}


class NotFoundError(TrustLensError):
    """Raised when a requested resource cannot be located."""


class ValidationFailedError(TrustLensError):
    """Raised when input data fails domain-level validation."""


class ConflictError(TrustLensError):
    """Raised when an operation conflicts with existing state."""


class AuthenticationError(TrustLensError):
    """Raised when authentication credentials are missing or invalid."""


class AuthorizationError(TrustLensError):
    """Raised when an authenticated user lacks required permissions."""


class ExternalServiceError(TrustLensError):
    """Raised when a call to an external service or API fails."""


class EngineProcessingError(TrustLensError):
    """Raised when an AI engine pipeline fails to process content."""


# ----------------------------------------------------------------------
# Standard API response helpers
# ----------------------------------------------------------------------


def success_response(
    data: Any = None,
    message: str = "Request completed successfully",
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a standardized success response envelope.

    Args:
        data: The primary response payload.
        message: A human-readable summary of the outcome.
        meta: Optional metadata (e.g. pagination info).

    Returns:
        dict[str, Any]: A standardized success response dictionary.
    """
    return {
        "success": True,
        "message": message,
        "data": data,
        "meta": meta or {},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


def error_response(
    message: str,
    error_code: str = "internal_error",
    details: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a standardized error response envelope.

    Args:
        message: A human-readable description of the error.
        error_code: A short, machine-readable error identifier.
        details: Optional structured context about the error.

    Returns:
        dict[str, Any]: A standardized error response dictionary.
    """
    return {
        "success": False,
        "message": message,
        "error_code": error_code,
        "details": details or {},
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


# ----------------------------------------------------------------------
# Startup and shutdown utilities
# ----------------------------------------------------------------------


def on_startup() -> None:
    """Perform application startup initialization.

    Configures logging and ensures required runtime directories exist.
    Intended to be invoked from the FastAPI application's lifespan
    handler.
    """
    configure_logging()
    os.makedirs(settings.LOG_DIR, exist_ok=True)
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs(settings.AI_MODEL_CACHE_DIR, exist_ok=True)

    logger.info(
        "%s starting up | env=%s | debug=%s",
        settings.APP_NAME,
        settings.APP_ENV,
        settings.APP_DEBUG,
    )


def on_shutdown() -> None:
    """Perform application shutdown cleanup.

    Intended to be invoked from the FastAPI application's lifespan
    handler when the application is shutting down.
    """
    logger.info("%s shutting down", settings.APP_NAME)


# ----------------------------------------------------------------------
# Health status utilities
# ----------------------------------------------------------------------


def get_uptime_seconds() -> float:
    """Compute how long the application has been running.

    Returns:
        float: Elapsed time, in seconds, since ``APP_START_TIME``.
    """
    return round(time.monotonic() - APP_START_TIME, 3)


def get_health_status() -> dict[str, Any]:
    """Build a standardized health-check payload.

    Returns:
        dict[str, Any]: Basic service health information, including
            status, application name/version, environment, and uptime.
    """
    return {
        "status": "ok",
        "app_name": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.APP_ENV,
        "uptime_seconds": get_uptime_seconds(),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }