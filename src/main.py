"""FastAPI application entry point with async lifespan management."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import ORJSONResponse

from src.api.v1.reward import router as reward_v1_router
from src.cache.memory_cache import MemoryCache
from src.cache.redis_cache import RedisCache
from src.core.config import get_settings, load_policy_config
from src.schema.models import HealthResponse
from src.utils.cac_service import CACService
from src.utils.persona_service import PersonaService
from src.utils.policy_engine import PolicyEngine
from src.services.reward_service import RewardService

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application startup and shutdown lifecycle.

    On startup:
        - Load settings and policy configuration.
        - Connect to Redis (or fall back to in-memory cache).
        - Wire up all service dependencies.

    On shutdown:
        - Close the cache backend cleanly.
    """
    settings = get_settings()

    # ── Configure logging ────────────────────────────────────────
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )

    # ── Load policy ──────────────────────────────────────────────
    policy = load_policy_config(settings.policy_config_path)
    logger.info("Policy v%s loaded from %s", policy.policy_version, settings.policy_config_path)

    # ── Initialize cache backend ─────────────────────────────────
    cache = None
    redis_status = "disconnected"

    if settings.redis_enabled:
        try:
            redis_cache = RedisCache(settings.redis_url)
            await redis_cache.connect()
            cache = redis_cache
            redis_status = "connected"
            logger.info("Using Redis cache backend")
        except Exception as exc:
            logger.warning("Redis unavailable (%s) – falling back to in-memory cache", exc)

    if cache is None:
        cache = MemoryCache()
        redis_status = "fallback_memory"
        logger.info("Using in-memory cache backend")

    # ── Wire services ────────────────────────────────────────────
    persona_service = PersonaService(settings.persona_data_path, cache)
    policy_engine = PolicyEngine(policy, cache)
    cac_service = CACService(policy, cache)
    reward_service = RewardService(
        policy=policy,
        cache=cache,
        persona_service=persona_service,
        policy_engine=policy_engine,
        cac_service=cac_service,
    )

    # ── Attach to app state ──────────────────────────────────────
    app.state.reward_service = reward_service
    app.state.cache = cache
    app.state.policy = policy
    app.state.redis_status = redis_status

    yield

    # ── Shutdown ─────────────────────────────────────────────────
    await cache.close()
    logger.info("Application shutdown complete")


app = FastAPI(
    title="Reward Decision Service",
    description="Low-latency microservice that returns deterministic reward outcomes for transactions.",
    version="1.0.0",
    default_response_class=ORJSONResponse,
    lifespan=lifespan,
)

# ── Mount versioned routers ──────────────────────────────────────
app.include_router(reward_v1_router, prefix="/api/v1")


@app.get("/health", response_model=HealthResponse, tags=["Health"])
async def health_check() -> HealthResponse:
    """Return service health status including Redis connectivity and policy version."""
    return HealthResponse(
        status="healthy",
        redis=app.state.redis_status,
        policy_version=app.state.policy.policy_version,
    )
