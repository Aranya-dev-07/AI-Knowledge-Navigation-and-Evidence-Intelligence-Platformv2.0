"""Database layer configuration.

Configures the asynchronous SQLAlchemy engine, session factory, and
declarative base used across the TrustLens AI backend, along with a
FastAPI-compatible session dependency, initialization, and health-check
utilities.
"""

from collections.abc import AsyncGenerator
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from core.config import settings
from core.system import get_logger

logger = get_logger("trustlens.database")


class Base(DeclarativeBase):
    """Declarative base class for all ORM models."""


def _build_engine_kwargs() -> dict[str, Any]:
    """Build engine keyword arguments appropriate for the active
    database backend.

    SQLite connections do not support the same pooling parameters as
    PostgreSQL, so pool-related options are only applied when running
    against PostgreSQL.

    Returns:
        dict[str, Any]: Keyword arguments to pass to
            ``create_async_engine``.
    """
    kwargs: dict[str, Any] = {
        "echo": settings.APP_DEBUG,
        "future": True,
    }

    if not settings.sqlalchemy_database_uri.startswith("sqlite"):
        kwargs.update(
            pool_pre_ping=True,
            pool_size=5,
            max_overflow=10,
        )

    return kwargs


engine: AsyncEngine = create_async_engine(
    settings.sqlalchemy_database_uri,
    **_build_engine_kwargs(),
)

async_session_factory: async_sessionmaker[AsyncSession] = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
    autocommit=False,
)


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """Provide a request-scoped async database session.

    Intended for use as a FastAPI dependency. Ensures the session is
    committed on success, rolled back on error, and always closed
    afterwards.

    Yields:
        AsyncSession: An active database session bound to the current
            request.

    Raises:
        Exception: Re-raises any exception encountered during the
            request after rolling back the session.
    """
    session = async_session_factory()
    try:
        yield session
        await session.commit()
    except Exception:
        await session.rollback()
        logger.exception("Database session rolled back due to an error")
        raise
    finally:
        await session.close()


async def init_db() -> None:
    """Initialize the database schema.

    Creates all tables registered against ``Base.metadata`` if they do
    not already exist. Intended to be called once during application
    startup.

    Raises:
        Exception: If the schema could not be created.
    """
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)
        logger.info("Database schema initialized successfully")
    except Exception:
        logger.exception("Failed to initialize database schema")
        raise


async def close_db() -> None:
    """Dispose of the database engine and release all pooled
    connections.

    Intended to be called once during application shutdown for a
    graceful cleanup.
    """
    await engine.dispose()
    logger.info("Database engine disposed")


async def check_db_connection() -> bool:
    """Check whether the database is reachable.

    Executes a trivial query against the database to verify
    connectivity, without relying on any application tables existing.

    Returns:
        bool: ``True`` if the database responded successfully,
            ``False`` otherwise.
    """
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception:
        logger.exception("Database connectivity check failed")
        return False