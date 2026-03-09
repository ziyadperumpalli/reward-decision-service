"""In-memory cache backend with TTL support."""

import asyncio
import time
from typing import Optional

from src.cache.base import CacheBackend


class MemoryCache(CacheBackend):
    """Async-compatible in-memory cache with TTL support.

    Note:
        This cache is per-process. When running with multiple Uvicorn
        workers, each worker has its own independent cache instance.
        Use Redis for shared state across workers.
    """

    def __init__(self) -> None:
        self._store: dict[str, tuple[str, Optional[float]]] = {}
        self._lock = asyncio.Lock()

    def _is_expired(self, key: str) -> bool:
        """Check if a key has expired and evict it if so."""
        if key not in self._store:
            return True
        _, expiry = self._store[key]
        if expiry is not None and time.monotonic() > expiry:
            del self._store[key]
            return True
        return False

    async def get(self, key: str) -> Optional[str]:
        """Get a value by key. Returns None if not found or expired."""
        async with self._lock:
            if self._is_expired(key):
                return None
            return self._store[key][0]

    async def set(self, key: str, value: str, ttl: Optional[int] = None) -> None:
        """Set a key-value pair with optional TTL in seconds."""
        async with self._lock:
            expiry = time.monotonic() + ttl if ttl else None
            self._store[key] = (value, expiry)

    async def delete(self, key: str) -> None:
        """Delete a key."""
        async with self._lock:
            self._store.pop(key, None)

    async def incrbyfloat(self, key: str, amount: float, ttl: Optional[int] = None) -> float:
        """Atomically increment a float value. Creates key with 0.0 if not exists."""
        async with self._lock:
            if self._is_expired(key):
                current = 0.0
                expiry = time.monotonic() + ttl if ttl else None
            else:
                current = float(self._store[key][0])
                expiry = self._store[key][1]
                if ttl is not None:
                    expiry = time.monotonic() + ttl

            new_value = current + amount
            self._store[key] = (str(new_value), expiry)
            return new_value

    async def exists(self, key: str) -> bool:
        """Check if a key exists and is not expired."""
        async with self._lock:
            return not self._is_expired(key)

    async def close(self) -> None:
        """Clear the in-memory store."""
        async with self._lock:
            self._store.clear()

    async def ping(self) -> bool:
        """In-memory cache is always available."""
        return True
