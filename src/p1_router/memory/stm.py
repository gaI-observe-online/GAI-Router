"""P1 Router — Short-Term Memory (STM).

Redis-backed short-term memory for session state, recent routing decisions,
and caching. TTL-based eviction with configurable expiration.

Layer: Hot / L1 — Fastest access, smallest capacity, highest volatility.
"""
from __future__ import annotations

import json
from typing import Any, Optional

import structlog

from p1_router.core.config import get_settings

logger = structlog.get_logger()

# Lazy-initialized Redis connection
_redis_client = None


async def _get_redis():
    """Get or create Redis client."""
    global _redis_client
    if _redis_client is None:
        import redis.asyncio as redis
        settings = get_settings()
        _redis_client = redis.from_url(
            settings.redis_url,
            encoding="utf-8",
            decode_responses=True,
        )
    return _redis_client


async def stm_get(key: str) -> Optional[Any]:
    """Get value from short-term memory.

    Args:
        key: Memory key.

    Returns:
        Stored value or None if not found/expired.
    """
    try:
        redis = await _get_redis()
        value = await redis.get(key)
        if value is None:
            return None
        return json.loads(value)
    except Exception as exc:
        logger.warning("stm.get_error", key=key, error=str(exc))
        return None


async def stm_set(key: str, value: Any, ttl_seconds: int = 3600) -> bool:
    """Set value in short-term memory.

    Args:
        key: Memory key.
        value: Value to store (JSON-serializable).
        ttl_seconds: Time-to-live in seconds (default 1 hour).

    Returns:
        True if set successfully, False otherwise.
    """
    try:
        redis = await _get_redis()
        await redis.setex(key, ttl_seconds, json.dumps(value))
        return True
    except Exception as exc:
        logger.warning("stm.set_error", key=key, error=str(exc))
        return False


async def stm_delete(key: str) -> bool:
    """Delete value from short-term memory.

    Args:
        key: Memory key.

    Returns:
        True if deleted, False otherwise.
    """
    try:
        redis = await _get_redis()
        await redis.delete(key)
        return True
    except Exception as exc:
        logger.warning("stm.delete_error", key=key, error=str(exc))
        return False


async def stm_exists(key: str) -> bool:
    """Check if key exists in short-term memory.

    Args:
        key: Memory key.

    Returns:
        True if key exists, False otherwise.
    """
    try:
        redis = await _get_redis()
        return bool(await redis.exists(key))
    except Exception as exc:
        logger.warning("stm.exists_error", key=key, error=str(exc))
        return False
