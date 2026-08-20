"""Request correlation, secure headers and rate limiting middleware."""

import time

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse

from app.core.cache import get_cache
from app.core.config import settings
from app.core.exceptions import ErrorCode
from app.core.logging import get_logger, log_event, new_request_id, request_id_ctx
from app.ingestion.hashing import hash_identifier

logger = get_logger("app.request")

SECURE_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
}


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or new_request_id()
        token = request_id_ctx.set(request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            request_id_ctx.reset(token)
        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        log_event(
            logger,
            "http_request",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
            request_id=request_id,
        )
        return response


class SecureHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        response = await call_next(request)
        for header, value in SECURE_HEADERS.items():
            response.headers.setdefault(header, value)
        if settings.app_env != "development":
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


def _limit_for(path: str) -> int:
    prefix = settings.api_v1_prefix
    if path.startswith(f"{prefix}/auth"):
        return settings.rate_limit_auth_per_minute
    if path.startswith(f"{prefix}/evidence"):
        return settings.rate_limit_search_per_minute
    if path.startswith(f"{prefix}/clinical"):
        return settings.rate_limit_clinical_per_minute
    if path.startswith(f"{prefix}/reports"):
        return settings.rate_limit_reports_per_minute
    return settings.rate_limit_default_per_minute


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Fixed-window limiter backed by Redis, or memory when Redis is absent."""

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        if not settings.rate_limit_enabled or request.url.path.startswith("/health"):
            return await call_next(request)

        client = request.client.host if request.client else "unknown"
        identity = hash_identifier(f"{client}:{request.headers.get('authorization', '')}")
        window = int(time.time() // 60)
        limit = _limit_for(request.url.path)
        key = f"ratelimit:{identity}:{request.url.path}:{window}"
        count = await get_cache().incr_with_ttl(key, 60)
        if count > limit:
            return JSONResponse(
                status_code=429,
                content={
                    "error": {
                        "code": ErrorCode.RATE_LIMITED.value,
                        "message": "Too many requests. Please retry later.",
                        "details": {"limit_per_minute": limit},
                    }
                },
                headers={"Retry-After": "60"},
            )
        response = await call_next(request)
        response.headers["X-RateLimit-Limit"] = str(limit)
        response.headers["X-RateLimit-Remaining"] = str(max(limit - count, 0))
        return response
