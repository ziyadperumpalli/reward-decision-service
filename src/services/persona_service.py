"""Persona lookup service with caching."""

import json
import logging
from pathlib import Path
from typing import Optional

from src.cache.base import CacheBackend

logger = logging.getLogger(__name__)

DEFAULT_PERSONA = "NEW"
PERSONA_CACHE_TTL = 3600  # 1 hour


class PersonaService:
    """Service for looking up user personas from a mocked data source.

    Personas are loaded from a local JSON file at startup and cached
    per-user in the cache backend.  Unknown users default to ``NEW``.

    Args:
        data_path: Filesystem path to the personas JSON file.
        cache: Cache backend instance.
    """

    def __init__(self, data_path: str, cache: CacheBackend) -> None:
        self._cache = cache
        self._personas: dict[str, str] = {}
        self._load_personas(data_path)

    def _load_personas(self, data_path: str) -> None:
        """Load persona mappings from a JSON file."""
        path = Path(data_path)
        if path.exists():
            with open(path, "r") as f:
                self._personas = json.load(f)
            logger.info("Loaded %d persona mappings from %s", len(self._personas), data_path)
        else:
            logger.warning("Persona data file not found: %s – using defaults", data_path)

    async def get_persona(self, user_id: str) -> str:
        """Get the persona for a user.

        Checks the cache first; on miss, falls back to the in-memory
        map and caches the result.

        Args:
            user_id: The user identifier.

        Returns:
            Persona string: ``NEW``, ``RETURNING``, or ``POWER``.
        """
        cache_key = f"persona:{user_id}"

        cached = await self._cache.get(cache_key)
        if cached is not None:
            return cached

        persona = self._personas.get(user_id, DEFAULT_PERSONA)
        await self._cache.set(cache_key, persona, ttl=PERSONA_CACHE_TTL)
        return persona
