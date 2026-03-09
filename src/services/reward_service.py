"""Core reward decision service orchestrating all components."""

import logging
from datetime import datetime, timezone
from uuid import UUID, uuid5, NAMESPACE_URL

import orjson

from src.cache.base import CacheBackend
from src.core.config import PolicyConfig
from src.schema.models import RewardRequest, RewardResponse
from src.utils.cac_service import CACService
from src.utils.persona_service import PersonaService
from src.utils.policy_engine import PolicyEngine

logger = logging.getLogger(__name__)


class RewardService:
    """Orchestrates the full reward decision flow.

    Flow:
        1. Check idempotency cache for a previously computed result.
        2. Look up the user's persona.
        3. Calculate XP and select reward type via the policy engine.
        4. Enforce daily CAC cap – switch to XP if cap is exceeded.
        5. Record cooldown timestamp and CAC spend.
        6. Cache the response and return it.

    Args:
        policy: Loaded policy configuration.
        cache: Cache backend instance.
        persona_service: Persona lookup service.
        policy_engine: Policy evaluation engine.
        cac_service: CAC cap tracking service.
    """

    def __init__(
        self,
        policy: PolicyConfig,
        cache: CacheBackend,
        persona_service: PersonaService,
        policy_engine: PolicyEngine,
        cac_service: CACService,
    ) -> None:
        self._policy = policy
        self._cache = cache
        self._persona_service = persona_service
        self._policy_engine = policy_engine
        self._cac_service = cac_service

    @staticmethod
    def _build_idem_key(request: RewardRequest) -> str:
        """Build the idempotency key from request fields."""
        return f"idem:{request.txn_id}:{request.user_id}:{request.merchant_id}"

    @staticmethod
    def _generate_decision_id(idem_key: str) -> UUID:
        """Generate a deterministic UUID5 from the idempotency key."""
        return uuid5(NAMESPACE_URL, idem_key)

    async def decide(self, request: RewardRequest) -> RewardResponse:
        """Process a reward decision for a transaction.

        This method is **idempotent**: repeated calls with the same
        ``txn_id + user_id + merchant_id`` return an identical response.

        Args:
            request: Validated reward decision request.

        Returns:
            Reward decision response.
        """
        idem_key = self._build_idem_key(request)

        # ── Step 1: idempotency cache check ──────────────────────────
        cached = await self._cache.get(idem_key)
        if cached is not None:
            logger.debug("Idempotency cache HIT for %s", idem_key)
            data = orjson.loads(cached)
            return RewardResponse(**data)

        # ── Step 2: deterministic decision ID ────────────────────────
        decision_id = self._generate_decision_id(idem_key)

        # ── Step 3: persona lookup ───────────────────────────────────
        persona = await self._persona_service.get_persona(request.user_id)
        persona_multiplier = self._policy_engine.get_persona_multiplier(persona)

        # ── Step 4: XP calculation ───────────────────────────────────
        xp = self._policy_engine.calculate_xp(request.amount, persona_multiplier)

        # ── Step 5: reward type selection ────────────────────────────
        reason_codes: list[str] = []

        if self._policy.feature_flags.prefer_xp_mode:
            reward_type = "XP"
            reason_codes.append("PREFER_XP_MODE")
        elif await self._policy_engine.check_cooldown(request.user_id):
            reward_type = "XP"
            reason_codes.append("COOLDOWN_ACTIVE")
        else:
            reward_type = self._policy_engine.select_reward_type(idem_key)

        # ── Step 6: monetary reward value ────────────────────────────
        reward_value = self._policy_engine.calculate_reward_value(
            reward_type, request.amount
        )

        # ── Step 7: CAC cap enforcement ──────────────────────────────
        cac_remaining = await self._cac_service.get_remaining_cap(
            request.user_id, persona
        )

        if reward_type != "XP" and reward_value > 0:
            if reward_value > cac_remaining:
                logger.info(
                    "CAC cap exceeded for user %s (need=%d, remaining=%.2f)",
                    request.user_id,
                    reward_value,
                    cac_remaining,
                )
                reward_type = "XP"
                reward_value = 0
                reason_codes.append("CAC_CAP_EXCEEDED")
            else:
                await self._cac_service.record_spend(request.user_id, reward_value)
                cac_remaining -= reward_value

        # ── Standard reason codes ────────────────────────────────────
        if reward_type == "XP":
            if "PREFER_XP_MODE" not in reason_codes and "COOLDOWN_ACTIVE" not in reason_codes and "CAC_CAP_EXCEEDED" not in reason_codes:
                reason_codes.append("XP_REWARD")
        else:
            reason_codes.append(f"{reward_type}_REWARD")

        if persona_multiplier != 1.0:
            reason_codes.append("PERSONA_MULTIPLIER_APPLIED")

        reason_codes.append("XP_CALCULATED")

        # ── Step 8: record cooldown timestamp ────────────────────────
        await self._policy_engine.record_reward_timestamp(request.user_id)

        # ── Build response ───────────────────────────────────────────
        now_iso = datetime.now(timezone.utc).isoformat()
        response = RewardResponse(
            decision_id=decision_id,
            policy_version=self._policy.policy_version,
            reward_type=reward_type,
            reward_value=reward_value,
            xp=xp,
            reason_codes=reason_codes,
            meta={
                "persona": persona,
                "persona_multiplier": persona_multiplier,
                "cac_remaining": cac_remaining,
                "policy_evaluated_at": now_iso,
            },
        )

        # ── Step 9: cache for idempotency ────────────────────────────
        serialized = orjson.dumps(response.model_dump(mode="json")).decode("utf-8")
        await self._cache.set(
            idem_key,
            serialized,
            ttl=self._policy.idempotency.ttl_seconds,
        )

        logger.debug("Reward decided for %s → %s", idem_key, reward_type)
        return response
