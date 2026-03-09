"""Unit tests for idempotency behavior."""

import pytest
from datetime import datetime, timezone

from src.schema.models import RewardRequest
from src.services.reward_service import RewardService


def _make_request(**overrides) -> RewardRequest:
    """Create a RewardRequest with sensible defaults."""
    defaults = {
        "txn_id": "txn_idem_001",
        "user_id": "user_new",
        "merchant_id": "merchant_01",
        "amount": 1500.0,
        "txn_type": "PURCHASE",
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    defaults.update(overrides)
    return RewardRequest(**defaults)


class TestIdempotency:
    """Tests for idempotent reward decision handling."""

    @pytest.mark.asyncio
    async def test_same_request_returns_same_response(self, reward_service: RewardService):
        """Identical requests must return the exact same response."""
        request = _make_request()

        response1 = await reward_service.decide(request)
        response2 = await reward_service.decide(request)

        assert response1.decision_id == response2.decision_id
        assert response1.reward_type == response2.reward_type
        assert response1.reward_value == response2.reward_value
        assert response1.xp == response2.xp
        assert response1.policy_version == response2.policy_version
        assert response1.reason_codes == response2.reason_codes

    @pytest.mark.asyncio
    async def test_different_txn_id_gives_different_decision(self, reward_service: RewardService):
        """Different txn_ids should produce different decision_ids."""
        req1 = _make_request(txn_id="txn_A")
        req2 = _make_request(txn_id="txn_B")

        res1 = await reward_service.decide(req1)
        res2 = await reward_service.decide(req2)

        assert res1.decision_id != res2.decision_id

    @pytest.mark.asyncio
    async def test_different_user_id_gives_different_decision(self, reward_service: RewardService):
        """Different user_ids should produce different decision_ids."""
        req1 = _make_request(user_id="user_new")
        req2 = _make_request(user_id="user_power")

        res1 = await reward_service.decide(req1)
        res2 = await reward_service.decide(req2)

        assert res1.decision_id != res2.decision_id

    @pytest.mark.asyncio
    async def test_different_merchant_id_gives_different_decision(self, reward_service: RewardService):
        """Different merchant_ids should produce different decision_ids."""
        req1 = _make_request(merchant_id="merchant_X")
        req2 = _make_request(merchant_id="merchant_Y")

        res1 = await reward_service.decide(req1)
        res2 = await reward_service.decide(req2)

        assert res1.decision_id != res2.decision_id

    @pytest.mark.asyncio
    async def test_deterministic_decision_id(self, reward_service: RewardService):
        """decision_id is a deterministic UUID5 derived from the idempotency key."""
        from uuid import uuid5, NAMESPACE_URL

        request = _make_request(txn_id="txn_det", user_id="user_det", merchant_id="m_det")
        response = await reward_service.decide(request)

        expected_id = uuid5(NAMESPACE_URL, "idem:txn_det:user_det:m_det")
        assert response.decision_id == expected_id

    @pytest.mark.asyncio
    async def test_idempotency_survives_multiple_calls(self, reward_service: RewardService):
        """Calling the same request 10 times must always return identical results."""
        request = _make_request(txn_id="txn_repeat")

        first = await reward_service.decide(request)
        for _ in range(9):
            result = await reward_service.decide(request)
            assert result.decision_id == first.decision_id
            assert result.reward_type == first.reward_type
            assert result.xp == first.xp

    @pytest.mark.asyncio
    async def test_cache_hit_returns_same_meta(self, reward_service: RewardService):
        """Cache-hit responses must preserve the meta field exactly."""
        request = _make_request(txn_id="txn_meta")

        res1 = await reward_service.decide(request)
        res2 = await reward_service.decide(request)

        assert res1.meta == res2.meta
