"""Daily Customer Acquisition Cost (CAC) cap tracking service."""

import logging
from datetime import datetime, timedelta, timezone

from src.cache.base import CacheBackend
from src.core.config import PolicyConfig

logger = logging.getLogger(__name__)


class CACService:
    """Tracks and enforces daily monetary reward caps per user.

    The CAC cap prevents excessive monetary rewards by limiting
    the total reward value per user per day based on their persona.

    Args:
        policy: Loaded policy configuration.
        cache: Cache backend instance.
    """

    def __init__(self, policy: PolicyConfig, cache: CacheBackend) -> None:
        self._policy = policy
        self._cache = cache

    @staticmethod
    def _get_date_key() -> str:
        """Get the current UTC date string for cache key construction."""
        return datetime.now(timezone.utc).strftime("%Y-%m-%d")

    @staticmethod
    def _seconds_until_midnight() -> int:
        """Calculate seconds remaining until the next UTC midnight."""
        now = datetime.now(timezone.utc)
        next_midnight = (now + timedelta(days=1)).replace(
            hour=0, minute=0, second=0, microsecond=0
        )
        return max(int((next_midnight - now).total_seconds()), 1)

    async def get_remaining_cap(self, user_id: str, persona: str) -> float:
        """Get the remaining daily CAC cap for a user.

        Args:
            user_id: The user identifier.
            persona: The user's persona (NEW, RETURNING, POWER).

        Returns:
            Remaining cap value in rupees.
        """
        cap = self._policy.daily_cac_cap.get(persona, 200.0)
        date_key = self._get_date_key()
        cache_key = f"cac:{user_id}:{date_key}"

        current_raw = await self._cache.get(cache_key)
        current = float(current_raw) if current_raw else 0.0

        return max(0.0, cap - current)

    async def record_spend(self, user_id: str, reward_value: float) -> float:
        """Record a monetary reward spend against the daily cap.

        Args:
            user_id: The user identifier.
            reward_value: The monetary reward value to record.

        Returns:
            New cumulative spend for the day.
        """
        date_key = self._get_date_key()
        cache_key = f"cac:{user_id}:{date_key}"
        ttl = self._seconds_until_midnight()

        new_total = await self._cache.incrbyfloat(cache_key, reward_value, ttl=ttl)
        logger.debug(
            "CAC spend recorded for %s: %.2f (daily total: %.2f)",
            user_id,
            reward_value,
            new_total,
        )
        return new_total
