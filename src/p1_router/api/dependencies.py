"""P1 Router — API Dependencies.

Shared FastAPI dependencies for database, cache, and authentication.
"""
from __future__ import annotations

from typing import AsyncGenerator

import redis.asyncio as redis
import structlog
from fastapi import Request

from p1_router.core.config import get_settings

logger = structlog.get_logger()

# Connection pools (initialized lazily)
_redis_pool: redis.Redis | None = None


async def get_redis() -> AsyncGenerator[redis.Redis, None]:
    """Get Redis connection from pool.

    Yields:
        Redis client instance.
    """
    global _redis_pool
    if _redis_pool is None:
        settings = get_settings()
        _redis_pool = redis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
        logger.info("redis.connected", url=settings.redis_url)
    try:
        yield _redis_pool
    except Exception as exc:
        logger.error("redis.error", error=str(exc))
        raise


async def get_request_id(request: Request) -> str:
    """Extract request ID from request state or headers.

    Args:
        request: FastAPI request object.

    Returns:
        Request ID string.
    """
    return getattr(request.state, "request_id", "unknown")


async def get_db() -> AsyncGenerator[None, None]:
    """Get database connection.

    Placeholder for PostgreSQL/TimescaleDB connection pool.
    In production, this would yield an asyncpg connection.
    """
    # TODO: Implement asyncpg connection pool
    yield None
