"""Async Redis cache backend."""

import logging
from typing import Optional

import redis.asyncio as aioredis

from src.cache.base import CacheBackend

logger = logging.getLogger(__name__)


class RedisCache(CacheBackend):
    """Async Redis cache backend using redis.asyncio with connection pooling.

    Args:
        url: Redis connection URL (e.g. ``redis://localhost:6379/0``).
    """

    def __init__(self, url: str) -> None:
        self._url = url
        self._redis: Optional[aioredis.Redis] = None

    async def connect(self) -> None:
        """Establish an async connection pool to Redis."""
        self._redis = aioredis.from_url(
            self._url,
            encoding="utf-8",
            decode_responses=True,
            max_connections=50,
        )
        await self._redis.ping()
        logger.info("Connected to Redis at %s", self._url)

    async def get(self, key: str) -> Optional[str]:
        """Get a value by key."""
        return await self._redis.get(key)

    async def set(self, key: str, value: str, ttl: Optional[int] = None) -> None:
        """Set a key-value pair with optional TTL in seconds."""
        if ttl:
            await self._redis.setex(key, ttl, value)
        else:
            await self._redis.set(key, value)

    async def delete(self, key: str) -> None:
        """Delete a key."""
        await self._redis.delete(key)

    async def incrbyfloat(self, key: str, amount: float, ttl: Optional[int] = None) -> float:
        """Atomically increment a float value and optionally set TTL."""
        result = await self._redis.incrbyfloat(key, amount)
        if ttl:
            await self._redis.expire(key, ttl)
        return float(result)

    async def exists(self, key: str) -> bool:
        """Check if a key exists."""
        return bool(await self._redis.exists(key))

    async def close(self) -> None:
        """Close the Redis connection pool."""
        if self._redis:
            await self._redis.close()
            logger.info("Redis connection closed")

    async def ping(self) -> bool:
        """Check Redis connectivity."""
        try:
            if self._redis:
                return await self._redis.ping()
            return False
        except Exception:
            return False
