"""Abstract base class for cache backends."""

from abc import ABC, abstractmethod
from typing import Optional


class CacheBackend(ABC):
    """Abstract cache backend interface.

    All cache operations are async to support non-blocking I/O
    with both Redis and in-memory implementations.
    """

    @abstractmethod
    async def get(self, key: str) -> Optional[str]:
        """Get a value by key. Returns None if not found or expired."""
        ...

    @abstractmethod
    async def set(self, key: str, value: str, ttl: Optional[int] = None) -> None:
        """Set a key-value pair with optional TTL in seconds."""
        ...

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete a key."""
        ...

    @abstractmethod
    async def incrbyfloat(self, key: str, amount: float, ttl: Optional[int] = None) -> float:
        """Atomically increment a float value. Creates key with 0.0 if it does not exist."""
        ...

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Check if a key exists and is not expired."""
        ...

    @abstractmethod
    async def close(self) -> None:
        """Release resources held by the backend."""
        ...

    @abstractmethod
    async def ping(self) -> bool:
        """Return True if the backend is healthy."""
        ...
