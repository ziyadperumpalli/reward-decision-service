"""Policy evaluation engine for reward decisions."""

import hashlib
import logging
import random
from datetime import datetime, timezone
from typing import Optional

from src.cache.base import CacheBackend
from src.core.config import PolicyConfig

logger = logging.getLogger(__name__)


class PolicyEngine:
    """Evaluates reward policies to determine reward type and XP.

    All decisions are deterministic: the same idempotency key always
    produces the same reward type via seeded pseudo-random selection.

    Args:
        policy: Loaded policy configuration.
        cache: Cache backend for cooldown tracking.
    """

    def __init__(self, policy: PolicyConfig, cache: CacheBackend) -> None:
        self._policy = policy
        self._cache = cache

    def calculate_xp(self, amount: float, persona_multiplier: float) -> int:
        """Calculate XP points for a transaction.

        Formula::

            xp = min(amount * xp_per_rupee * persona_multiplier, max_xp_per_txn)

        Args:
            amount: Transaction amount in rupees.
            persona_multiplier: Multiplier based on user persona.

        Returns:
            Calculated XP points as an integer.
        """
        raw_xp = amount * self._policy.xp.xp_per_rupee * persona_multiplier
        return int(min(raw_xp, self._policy.xp.max_xp_per_txn))

    def select_reward_type(self, idem_key: str) -> str:
        """Deterministically select a reward type using configured weights.

        Uses SHA-256 of the idempotency key as a PRNG seed so repeated
        calls with the same key always return the same type.

        Args:
            idem_key: The idempotency key string.

        Returns:
            One of ``XP``, ``CHECKOUT``, or ``GOLD``.
        """
        seed = int(hashlib.sha256(idem_key.encode()).hexdigest(), 16) % (2**32)
        rng = random.Random(seed)

        weights = self._policy.reward_type_weights
        types = list(weights.keys())
        weight_values = list(weights.values())

        return rng.choices(types, weights=weight_values, k=1)[0]

    async def check_cooldown(self, user_id: str) -> bool:
        """Check if the user is within the cooldown window.

        Args:
            user_id: The user identifier.

        Returns:
            ``True`` if cooldown is active (should fallback to XP).
        """
        if not self._policy.feature_flags.cooldown_on_last_reward:
            return False

        last_reward_ts = await self._cache.get(f"last_reward:{user_id}")
        if not last_reward_ts:
            return False

        try:
            last_time = datetime.fromisoformat(last_reward_ts)
            now = datetime.now(timezone.utc)
            elapsed = (now - last_time).total_seconds()
            return elapsed < self._policy.feature_flags.cooldown_seconds
        except (ValueError, TypeError):
            return False

    async def record_reward_timestamp(self, user_id: str) -> None:
        """Record current UTC time as the user's last reward timestamp.

        Args:
            user_id: The user identifier.
        """
        now = datetime.now(timezone.utc).isoformat()
        ttl = self._policy.feature_flags.cooldown_seconds
        await self._cache.set(f"last_reward:{user_id}", now, ttl=ttl)

    def get_persona_multiplier(self, persona: str) -> float:
        """Get the XP multiplier for a persona.

        Args:
            persona: ``NEW``, ``RETURNING``, or ``POWER``.

        Returns:
            Multiplier value (defaults to 1.0 for unknown personas).
        """
        return self._policy.persona_multipliers.get(persona, 1.0)

    def calculate_reward_value(self, reward_type: str, amount: float) -> int:
        """Calculate monetary reward value for non-XP types.

        Args:
            reward_type: The selected reward type.
            amount: Transaction amount in rupees.

        Returns:
            Monetary reward value (0 for XP type).
        """
        if reward_type == "XP":
            return 0
        pct = self._policy.reward_value_pct.get(reward_type, 0.02)
        return int(amount * pct)
