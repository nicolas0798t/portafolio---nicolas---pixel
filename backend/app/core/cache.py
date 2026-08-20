import json
import time
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)


class CacheBackend:
    async def get(self, key: str) -> Any | None:
        raise NotImplementedError

    async def set(self, key: str, value: Any, ttl: int) -> None:
        raise NotImplementedError

    async def ping(self) -> bool:
        raise NotImplementedError

    async def incr_with_ttl(self, key: str, ttl: int) -> int:
        raise NotImplementedError


class InMemoryCache(CacheBackend):
    """Process-local fallback used in tests and when Redis is unavailable."""

    def __init__(self) -> None:
        self._store: dict[str, tuple[float, Any]] = {}

    async def get(self, key: str) -> Any | None:
        entry = self._store.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if expires_at < time.time():
            self._store.pop(key, None)
            return None
        return value

    async def set(self, key: str, value: Any, ttl: int) -> None:
        self._store[key] = (time.time() + ttl, value)

    async def ping(self) -> bool:
        return True

    async def incr_with_ttl(self, key: str, ttl: int) -> int:
        current = await self.get(key)
        value = int(current or 0) + 1
        await self.set(key, value, ttl)
        return value

    def clear(self) -> None:
        self._store.clear()


class RedisCache(CacheBackend):
    def __init__(self, url: str) -> None:
        from redis.asyncio import from_url

        self._redis = from_url(url, decode_responses=True)

    async def get(self, key: str) -> Any | None:
        raw = await self._redis.get(key)
        if raw is None:
            return None
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return raw

    async def set(self, key: str, value: Any, ttl: int) -> None:
        await self._redis.set(key, json.dumps(value, default=str), ex=ttl)

    async def ping(self) -> bool:
        return bool(await self._redis.ping())

    async def incr_with_ttl(self, key: str, ttl: int) -> int:
        pipeline = self._redis.pipeline()
        pipeline.incr(key)
        pipeline.expire(key, ttl)
        result = await pipeline.execute()
        return int(result[0])


_cache: CacheBackend | None = None


def get_cache() -> CacheBackend:
    global _cache
    if _cache is None:
        if settings.mock_external_services or not settings.redis_url:
            _cache = InMemoryCache()
        else:
            try:
                _cache = RedisCache(settings.redis_url)
            except Exception:  # pragma: no cover - defensive fallback
                logger.warning("Redis unavailable, falling back to in-memory cache")
                _cache = InMemoryCache()
    return _cache


def set_cache(backend: CacheBackend) -> None:
    global _cache
    _cache = backend
