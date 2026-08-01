"""TrustLens AI backend application entry point.

Initializes and configures the production FastAPI application: startup
and shutdown lifecycle, middleware stack (CORS, GZip, trusted hosts,
request logging), global exception handling, health/root endpoints,
and registration of the central versioned API router.
"""

import time
import uuid
from collections.abc import AsyncGenerator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import JSONResponse

from api.router import api_router
from core.config import settings
from core.system import (
    TrustLensError,
    error_response,
    get_health_status,
    get_logger,
    on_shutdown,
    on_startup,
    success_response,
)
from database.database import check_db_connection, close_db, init_db

logger = get_logger("trustlens.api")

OPENAPI_TAGS: list[dict[str, str]] = [
    {
        "name": "Authentication",
        "description": "User registration, login, token management, and identity.",
    },
    {
        "name": "Research",
        "description": "Content ingestion, document uploads, URL analysis, and claim extraction.",
    },
    {
        "name": "Verification",
        "description": "Claim verification, evidence evaluation, and report management.",
    },
    {
        "name": "System",
        "description": "Health checks and service status endpoints.",
    },
]

TRUSTED_HOSTS: list[str] = ["*"]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Manage application startup and shutdown lifecycle.

    Performs logging initialization, filesystem setup, and database
    schema initialization on startup, and gracefully disposes of the
    database engine on shutdown.

    Args:
        app: The FastAPI application instance.

    Yields:
        None: Control is yielded back to the application while it
            serves requests.
    """
    on_startup()

    if not await check_db_connection():
        logger.error("Database connectivity check failed during startup")
    else:
        logger.info("Database connectivity check passed")

    await init_db()

    yield

    await close_db()
    on_shutdown()


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "AI-powered research, verification, and knowledge intelligence "
        "platform. Analyzes content through a multi-stage pipeline that "
        "extracts factual claims, gathers evidence, and generates "
        "explainable verification reports."
    ),
    version=settings.APP_VERSION,
    openapi_tags=OPENAPI_TAGS,
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)


# ----------------------------------------------------------------------
# Middleware
# ----------------------------------------------------------------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=settings.CORS_ALLOW_CREDENTIALS,
    allow_methods=settings.cors_methods_list,
    allow_headers=settings.cors_headers_list,
)

app.add_middleware(TrustedHostMiddleware, allowed_hosts=TRUSTED_HOSTS)

app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.middleware("http")
async def request_logging_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Log incoming requests and their outcomes with timing information.

    Attaches a unique request ID to each request for traceability and
    logs the method, path, status code, and processing duration.

    Args:
        request: The incoming HTTP request.
        call_next: The next handler in the middleware chain.

    Returns:
        Response: The HTTP response, with an added ``X-Request-ID``
            header.
    """
    request_id = str(uuid.uuid4())
    start_time = time.monotonic()

    logger.info(
        "Request started | id=%s | method=%s | path=%s",
        request_id,
        request.method,
        request.url.path,
    )

    response = await call_next(request)

    duration_ms = round((time.monotonic() - start_time) * 1000, 2)
    response.headers["X-Request-ID"] = request_id

    logger.info(
        "Request completed | id=%s | method=%s | path=%s | status=%s | duration_ms=%s",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )

    return response


# ----------------------------------------------------------------------
# Global exception handlers
# ----------------------------------------------------------------------


@app.exception_handler(TrustLensError)
async def trustlens_error_handler(request: Request, exc: TrustLensError) -> JSONResponse:
    """Handle application-specific errors with a standardized response.

    Args:
        request: The incoming HTTP request that triggered the error.
        exc: The raised application-specific exception.

    Returns:
        JSONResponse: A standardized error response envelope.
    """
    logger.warning(
        "Application error | path=%s | error=%s | details=%s",
        request.url.path,
        exc.message,
        exc.details,
    )
    return JSONResponse(
        status_code=status.HTTP_400_BAD_REQUEST,
        content=error_response(
            message=exc.message,
            error_code=exc.__class__.__name__,
            details=exc.details,
        ),
    )


@app.exception_handler(RequestValidationError)
async def validation_error_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Handle request validation errors with a standardized response.

    Args:
        request: The incoming HTTP request that failed validation.
        exc: The raised request validation exception.

    Returns:
        JSONResponse: A standardized error response envelope containing
            the validation error details.
    """
    logger.warning("Validation error | path=%s | errors=%s", request.url.path, exc.errors())
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content=error_response(
            message="Request validation failed",
            error_code="validation_error",
            details={"errors": exc.errors()},
        ),
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Handle any unhandled exception with a standardized error response.

    Args:
        request: The incoming HTTP request that triggered the error.
        exc: The unhandled exception instance.

    Returns:
        JSONResponse: A standardized, generic error response envelope
            that avoids leaking internal error details to the client.
    """
    logger.exception("Unhandled exception | path=%s", request.url.path)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=error_response(
            message="An unexpected error occurred",
            error_code="internal_server_error",
        ),
    )


# ----------------------------------------------------------------------
# Root & health endpoints
# ----------------------------------------------------------------------


@app.get("/", tags=["System"], summary="API root")
async def root() -> dict[str, object]:
    """Return basic service metadata at the API root.

    Returns:
        dict[str, object]: A standardized response containing the
            application name, version, and environment.
    """
    return success_response(
        data={
            "name": settings.APP_NAME,
            "version": settings.APP_VERSION,
            "environment": settings.APP_ENV,
            "docs_url": "/docs",
        },
        message="Welcome to TrustLens AI",
    )


@app.get("/health", tags=["System"], summary="Health check")
async def health() -> dict[str, object]:
    """Report the current health status of the service and its
    dependencies.

    Returns:
        dict[str, object]: A standardized response containing service
            status, uptime, and database connectivity.
    """
    db_healthy = await check_db_connection()
    health_status = get_health_status()
    health_status["database"] = "connected" if db_healthy else "unavailable"

    return success_response(
        data=health_status,
        message="Service is healthy" if db_healthy else "Service is degraded",
    )


# ----------------------------------------------------------------------
# API router registration
# ----------------------------------------------------------------------

app.include_router(api_router)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.RELOAD,
        workers=settings.WORKERS,
    )