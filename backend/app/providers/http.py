import asyncio
import hashlib
import random
import time
from typing import Any

import httpx

from app.core.cache import get_cache
from app.core.config import settings
from app.core.exceptions import SourceTimeoutError, SourceUnavailableError
from app.core.logging import get_logger, log_event

logger = get_logger(__name__)


class CircuitBreaker:
    """Opens after repeated failures to stop hammering an external API."""

    def __init__(self, threshold: int, reset_seconds: int) -> None:
        self.threshold = threshold
        self.reset_seconds = reset_seconds
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def is_open(self) -> bool:
        if self._opened_at is None:
            return False
        if time.monotonic() - self._opened_at >= self.reset_seconds:
            self.reset()
            return False
        return True

    def record_success(self) -> None:
        self.reset()

    def record_failure(self) -> None:
        self._failures += 1
        if self._failures >= self.threshold:
            self._opened_at = time.monotonic()

    def reset(self) -> None:
        self._failures = 0
        self._opened_at = None


class RateLimiter:
    """Simple async token spacing to respect provider rate limits."""

    def __init__(self, requests_per_second: float) -> None:
        self._min_interval = 1.0 / requests_per_second if requests_per_second else 0.0
        self._lock = asyncio.Lock()
        self._last_call = 0.0

    async def acquire(self) -> None:
        if self._min_interval <= 0:
            return
        async with self._lock:
            elapsed = time.monotonic() - self._last_call
            wait_for = self._min_interval - elapsed
            if wait_for > 0:
                await asyncio.sleep(wait_for)
            self._last_call = time.monotonic()


class ResilientHTTPClient:
    """HTTP client with retries, exponential backoff, circuit breaker and cache."""

    def __init__(
        self,
        base_url: str,
        *,
        provider_name: str,
        requests_per_second: float = 3.0,
        timeout: float | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.provider_name = provider_name
        self.base_url = base_url.rstrip("/")
        self._timeout = timeout or settings.provider_timeout_seconds
        self._headers = {"User-Agent": f"{settings.app_name}/1.0"} | (headers or {})
        self._limiter = RateLimiter(requests_per_second)
        self._breaker = CircuitBreaker(
            settings.provider_circuit_breaker_threshold,
            settings.provider_circuit_breaker_reset_seconds,
        )
        self._client: httpx.AsyncClient | None = None

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url, timeout=self._timeout, headers=self._headers
            )
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    def _cache_key(self, path: str, params: dict[str, Any]) -> str:
        digest = hashlib.sha256(f"{path}?{sorted(params.items())}".encode()).hexdigest()
        return f"provider:{self.provider_name}:{digest}"

    async def get_text(
        self,
        path: str,
        params: dict[str, Any] | None = None,
        *,
        use_cache: bool = True,
        ttl: int | None = None,
    ) -> str:
        params = {k: v for k, v in (params or {}).items() if v not in (None, "")}
        cache = get_cache()
        key = self._cache_key(path, params)
        if use_cache:
            cached = await cache.get(key)
            if isinstance(cached, str):
                return cached

        if self._breaker.is_open:
            raise SourceUnavailableError(
                f"Provider '{self.provider_name}' is temporarily unavailable",
                details={"provider": self.provider_name, "reason": "circuit_open"},
            )

        last_error: Exception | None = None
        for attempt in range(settings.provider_max_retries):
            await self._limiter.acquire()
            started = time.monotonic()
            try:
                response = await self._get_client().get(path, params=params)
                response.raise_for_status()
                self._breaker.record_success()
                log_event(
                    logger,
                    "provider_request",
                    provider=self.provider_name,
                    path=path,
                    status=response.status_code,
                    latency_ms=int((time.monotonic() - started) * 1000),
                )
                text = response.text
                if use_cache:
                    await cache.set(key, text, ttl or settings.provider_cache_ttl_seconds)
                return text
            except httpx.TimeoutException as exc:
                last_error = exc
                self._breaker.record_failure()
            except httpx.HTTPStatusError as exc:
                last_error = exc
                if exc.response.status_code < 500 and exc.response.status_code != 429:
                    self._breaker.record_failure()
                    raise SourceUnavailableError(
                        f"Provider '{self.provider_name}' returned "
                        f"{exc.response.status_code}",
                        details={"provider": self.provider_name},
                    ) from exc
                self._breaker.record_failure()
            except httpx.HTTPError as exc:
                last_error = exc
                self._breaker.record_failure()

            backoff = (2**attempt) * 0.5 + random.uniform(0, 0.25)
            await asyncio.sleep(backoff)

        if isinstance(last_error, httpx.TimeoutException):
            raise SourceTimeoutError(
                f"Provider '{self.provider_name}' timed out",
                details={"provider": self.provider_name},
            ) from last_error
        raise SourceUnavailableError(
            f"Provider '{self.provider_name}' is unavailable",
            details={"provider": self.provider_name},
        ) from last_error
