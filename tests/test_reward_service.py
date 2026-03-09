"""Unit tests for reward decision logic."""

import pytest
from datetime import datetime, timezone

from src.schema.models import RewardRequest
from src.utils.policy_engine import PolicyEngine
from src.services.reward_service import RewardService


# ── Helper ───────────────────────────────────────────────────────
def _make_request(**overrides) -> RewardRequest:
    """Create a RewardRequest with sensible defaults, overriding as needed."""
    defaults = {
        "txn_id": "txn_001",
        "user_id": "user_new",
        "merchant_id": "merchant_01",
        "amount": 1000.0,
        "txn_type": "PURCHASE",
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    defaults.update(overrides)
    return RewardRequest(**defaults)


# ── XP Calculation Tests ─────────────────────────────────────────
class TestXPCalculation:
    """Tests for the XP calculation formula."""

    def test_basic_xp(self, policy_engine: PolicyEngine):
        """XP = amount * xp_per_rupee * persona_multiplier."""
        # 1000 * 0.1 * 1.0 = 100
        assert policy_engine.calculate_xp(1000.0, 1.0) == 100

    def test_xp_with_new_persona_multiplier(self, policy_engine: PolicyEngine):
        """NEW persona has 2x multiplier → 1000 * 0.1 * 2.0 = 200."""
        assert policy_engine.calculate_xp(1000.0, 2.0) == 200

    def test_xp_with_returning_persona_multiplier(self, policy_engine: PolicyEngine):
        """RETURNING persona has 1.5x multiplier → 1000 * 0.1 * 1.5 = 150."""
        assert policy_engine.calculate_xp(1000.0, 1.5) == 150

    def test_xp_capped_at_max(self, policy_engine: PolicyEngine):
        """XP should not exceed max_xp_per_txn (500)."""
        # 10000 * 0.1 * 2.0 = 2000 → capped at 500
        assert policy_engine.calculate_xp(10000.0, 2.0) == 500

    def test_xp_small_amount(self, policy_engine: PolicyEngine):
        """Small amounts produce proportionally small XP."""
        # 10 * 0.1 * 1.0 = 1
        assert policy_engine.calculate_xp(10.0, 1.0) == 1

    def test_xp_zero_multiplier(self, policy_engine: PolicyEngine):
        """Zero multiplier yields zero XP."""
        assert policy_engine.calculate_xp(1000.0, 0.0) == 0


# ── Reward Type Selection Tests ──────────────────────────────────
class TestRewardTypeSelection:
    """Tests for deterministic reward type selection."""

    def test_deterministic_selection(self, policy_engine: PolicyEngine):
        """Same idempotency key must always produce the same reward type."""
        key = "idem:txn_001:user_001:merchant_001"
        result1 = policy_engine.select_reward_type(key)
        result2 = policy_engine.select_reward_type(key)
        assert result1 == result2

    def test_different_keys_can_differ(self, policy_engine: PolicyEngine):
        """Different keys may produce different reward types (probabilistic)."""
        results = set()
        for i in range(100):
            key = f"idem:txn_{i}:user_{i}:merchant_{i}"
            results.add(policy_engine.select_reward_type(key))
        # With 100 different keys and weights 0.5/0.3/0.2, we expect multiple types
        assert len(results) > 1

    def test_valid_reward_type(self, policy_engine: PolicyEngine):
        """Selected type must be one of the configured types."""
        key = "idem:txn_test:user_test:merchant_test"
        result = policy_engine.select_reward_type(key)
        assert result in {"XP", "CHECKOUT", "GOLD"}


# ── Persona Multiplier Tests ────────────────────────────────────
class TestPersonaMultiplier:
    """Tests for persona multiplier lookup."""

    def test_new_persona(self, policy_engine: PolicyEngine):
        assert policy_engine.get_persona_multiplier("NEW") == 2.0

    def test_returning_persona(self, policy_engine: PolicyEngine):
        assert policy_engine.get_persona_multiplier("RETURNING") == 1.5

    def test_power_persona(self, policy_engine: PolicyEngine):
        assert policy_engine.get_persona_multiplier("POWER") == 1.0

    def test_unknown_persona_defaults_to_one(self, policy_engine: PolicyEngine):
        assert policy_engine.get_persona_multiplier("UNKNOWN") == 1.0


# ── Monetary Reward Value Tests ──────────────────────────────────
class TestRewardValue:
    """Tests for monetary reward value calculation."""

    def test_xp_has_zero_value(self, policy_engine: PolicyEngine):
        assert policy_engine.calculate_reward_value("XP", 5000.0) == 0

    def test_checkout_value(self, policy_engine: PolicyEngine):
        # 5000 * 0.02 = 100
        assert policy_engine.calculate_reward_value("CHECKOUT", 5000.0) == 100

    def test_gold_value(self, policy_engine: PolicyEngine):
        # 5000 * 0.05 = 250
        assert policy_engine.calculate_reward_value("GOLD", 5000.0) == 250


# ── Full Reward Decision Tests ───────────────────────────────────
class TestRewardDecision:
    """Integration-style tests for the full reward decision flow."""

    @pytest.mark.asyncio
    async def test_basic_decision(self, reward_service: RewardService):
        """A basic request should produce a valid response."""
        request = _make_request()
        response = await reward_service.decide(request)

        assert response.decision_id is not None
        assert response.policy_version == "test-1.0.0"
        assert response.reward_type in {"XP", "CHECKOUT", "GOLD"}
        assert response.xp >= 0
        assert response.reward_value >= 0
        assert len(response.reason_codes) > 0
        assert "persona" in response.meta

    @pytest.mark.asyncio
    async def test_xp_matches_formula(self, reward_service: RewardService):
        """XP in the response should match the formula for a NEW user."""
        request = _make_request(user_id="user_new", amount=1000.0)
        response = await reward_service.decide(request)

        # NEW persona → multiplier 2.0 → 1000 * 0.1 * 2.0 = 200
        assert response.xp == 200

    @pytest.mark.asyncio
    async def test_meta_contains_persona(self, reward_service: RewardService):
        """Response meta should include persona information."""
        request = _make_request(user_id="user_power")
        response = await reward_service.decide(request)

        assert response.meta["persona"] == "POWER"
        assert response.meta["persona_multiplier"] == 1.0
