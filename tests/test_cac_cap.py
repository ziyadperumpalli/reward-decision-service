"""Unit tests for CAC cap enforcement."""

import pytest
from datetime import datetime, timezone

from src.schema.models import RewardRequest
from src.utils.cac_service import CACService
from src.services.reward_service import RewardService


def _make_request(**overrides) -> RewardRequest:
    """Create a RewardRequest with sensible defaults."""
    defaults = {
        "txn_id": "txn_cac_001",
        "user_id": "user_new",
        "merchant_id": "merchant_01",
        "amount": 2000.0,
        "txn_type": "PURCHASE",
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    defaults.update(overrides)
    return RewardRequest(**defaults)


class TestCACCapEnforcement:
    """Tests for daily CAC cap tracking and enforcement."""

    @pytest.mark.asyncio
    async def test_initial_remaining_cap(self, cac_service: CACService):
        """A fresh user should have the full daily cap available."""
        remaining = await cac_service.get_remaining_cap("fresh_user", "NEW")
        assert remaining == 500.0  # NEW persona cap

    @pytest.mark.asyncio
    async def test_record_spend_reduces_cap(self, cac_service: CACService):
        """Recording a spend should reduce the remaining cap."""
        await cac_service.record_spend("user_cap_test", 100.0)
        remaining = await cac_service.get_remaining_cap("user_cap_test", "NEW")
        assert remaining == 400.0  # 500 - 100

    @pytest.mark.asyncio
    async def test_multiple_spends_accumulate(self, cac_service: CACService):
        """Multiple spends should accumulate correctly."""
        await cac_service.record_spend("user_accum", 100.0)
        await cac_service.record_spend("user_accum", 150.0)
        await cac_service.record_spend("user_accum", 50.0)
        remaining = await cac_service.get_remaining_cap("user_accum", "NEW")
        assert remaining == 200.0  # 500 - 300

    @pytest.mark.asyncio
    async def test_cap_cannot_go_negative(self, cac_service: CACService):
        """Remaining cap should never be negative."""
        await cac_service.record_spend("user_neg", 600.0)
        remaining = await cac_service.get_remaining_cap("user_neg", "NEW")
        assert remaining == 0.0

    @pytest.mark.asyncio
    async def test_different_persona_caps(self, cac_service: CACService):
        """Different personas should have different caps."""
        new_cap = await cac_service.get_remaining_cap("u1", "NEW")
        ret_cap = await cac_service.get_remaining_cap("u2", "RETURNING")
        pwr_cap = await cac_service.get_remaining_cap("u3", "POWER")

        assert new_cap == 500.0
        assert ret_cap == 300.0
        assert pwr_cap == 200.0


class TestCACCapInRewardDecision:
    """Tests that CAC cap is enforced during reward decisions."""

    @pytest.mark.asyncio
    async def test_cap_exceeded_falls_back_to_xp(
        self, reward_service: RewardService, cac_service: CACService
    ):
        """When CAC cap is exceeded, reward type should switch to XP."""
        # Pre-fill the CAC to near the limit for NEW persona (cap=500)
        await cac_service.record_spend("user_new", 495.0)

        # This request should exceed the cap if it picks a monetary reward
        # We'll make multiple requests with different txn_ids to find one
        # that would normally pick a monetary type
        found_cap_exceeded = False
        for i in range(50):
            request = _make_request(
                txn_id=f"txn_cap_{i}",
                user_id="user_new",
                amount=5000.0,  # Would give CHECKOUT=100 or GOLD=250
            )
            response = await reward_service.decide(request)

            if "CAC_CAP_EXCEEDED" in response.reason_codes:
                found_cap_exceeded = True
                assert response.reward_type == "XP"
                assert response.reward_value == 0
                break

        assert found_cap_exceeded, "Expected at least one request to hit CAC cap"

    @pytest.mark.asyncio
    async def test_within_cap_allows_monetary_reward(
        self, reward_service: RewardService
    ):
        """When within CAC cap, monetary rewards should be allowed."""
        # Use fresh user with full cap
        found_monetary = False
        for i in range(50):
            request = _make_request(
                txn_id=f"txn_allow_{i}",
                user_id="user_new",
                merchant_id=f"m_{i}",
                amount=500.0,
            )
            response = await reward_service.decide(request)

            if response.reward_type in ("CHECKOUT", "GOLD"):
                found_monetary = True
                assert response.reward_value > 0
                break

        assert found_monetary, "Expected at least one monetary reward within cap"
