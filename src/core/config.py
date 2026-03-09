"""Application settings and policy configuration loader."""

import yaml
from functools import lru_cache
from pathlib import Path
from typing import Dict

from pydantic import BaseModel
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    redis_url: str = "redis://localhost:6379/0"
    redis_enabled: bool = True
    workers: int = 4
    log_level: str = "info"
    policy_config_path: str = "src/core/policy.yaml"
    persona_data_path: str = "src/core/persona.json"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


class XPConfig(BaseModel):
    """XP calculation parameters."""

    xp_per_rupee: float
    max_xp_per_txn: int


class FeatureFlags(BaseModel):
    """Feature flag configuration."""

    prefer_xp_mode: bool = False
    cooldown_on_last_reward: bool = True
    cooldown_seconds: int = 60


class IdempotencyConfig(BaseModel):
    """Idempotency TTL configuration."""

    ttl_seconds: int = 86400


class PolicyConfig(BaseModel):
    """Complete policy configuration loaded from YAML."""

    policy_version: str
    reward_type_weights: Dict[str, float]
    xp: XPConfig
    persona_multipliers: Dict[str, float]
    daily_cac_cap: Dict[str, float]
    reward_value_pct: Dict[str, float] = {"CHECKOUT": 0.02, "GOLD": 0.05}
    feature_flags: FeatureFlags = FeatureFlags()
    idempotency: IdempotencyConfig = IdempotencyConfig()


def load_policy_config(path: str) -> PolicyConfig:
    """Load and validate policy configuration from a YAML file.

    Args:
        path: Filesystem path to the policy YAML file.

    Returns:
        Validated PolicyConfig instance.

    Raises:
        FileNotFoundError: If the config file does not exist.
    """
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"Policy config not found: {path}")

    with open(config_path, "r") as f:
        data = yaml.safe_load(f)

    return PolicyConfig(**data)


@lru_cache()
def get_settings() -> Settings:
    """Get cached application settings singleton."""
    return Settings()
