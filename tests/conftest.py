"""Shared test fixtures for the reward decision service."""

import pytest
import pytest_asyncio

from src.cache.memory_cache import MemoryCache
from src.config import PolicyConfig, XPConfig, FeatureFlags, IdempotencyConfig
from src.services.cac_service import CACService
from src.services.persona_service import PersonaService
from src.services.policy_engine import PolicyEngine
from src.services.reward_service import RewardService


@pytest.fixture
def policy() -> PolicyConfig:
    """Create a test policy configuration."""
    return PolicyConfig(
        policy_version="test-1.0.0",
        reward_type_weights={"XP": 0.5, "CHECKOUT": 0.3, "GOLD": 0.2},
        xp=XPConfig(xp_per_rupee=0.1, max_xp_per_txn=500),
        persona_multipliers={"NEW": 2.0, "RETURNING": 1.5, "POWER": 1.0},
        daily_cac_cap={"NEW": 500, "RETURNING": 300, "POWER": 200},
        reward_value_pct={"CHECKOUT": 0.02, "GOLD": 0.05},
        feature_flags=FeatureFlags(
            prefer_xp_mode=False,
            cooldown_on_last_reward=False,
            cooldown_seconds=60,
        ),
        idempotency=IdempotencyConfig(ttl_seconds=86400),
    )


@pytest_asyncio.fixture
async def cache() -> MemoryCache:
    """Create a fresh in-memory cache for each test."""
    c = MemoryCache()
    yield c
    await c.close()


@pytest_asyncio.fixture
async def persona_service(cache: MemoryCache) -> PersonaService:
    """Create a persona service with test data."""
    svc = PersonaService.__new__(PersonaService)
    svc._cache = cache
    svc._personas = {
        "user_new": "NEW",
        "user_returning": "RETURNING",
        "user_power": "POWER",
    }
    return svc


@pytest_asyncio.fixture
async def policy_engine(policy: PolicyConfig, cache: MemoryCache) -> PolicyEngine:
    """Create a policy engine with test config."""
    return PolicyEngine(policy, cache)


@pytest_asyncio.fixture
async def cac_service(policy: PolicyConfig, cache: MemoryCache) -> CACService:
    """Create a CAC service with test config."""
    return CACService(policy, cache)


@pytest_asyncio.fixture
async def reward_service(
    policy: PolicyConfig,
    cache: MemoryCache,
    persona_service: PersonaService,
    policy_engine: PolicyEngine,
    cac_service: CACService,
) -> RewardService:
    """Create a fully wired reward service for integration-style tests."""
    return RewardService(
        policy=policy,
        cache=cache,
        persona_service=persona_service,
        policy_engine=policy_engine,
        cac_service=cac_service,
    )
