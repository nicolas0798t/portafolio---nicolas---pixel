import asyncio

from fastapi import APIRouter
from sqlalchemy import text

from app.api.dependencies import DBSession, Registry
from app.core.cache import get_cache
from app.core.config import settings

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
async def health() -> dict[str, object]:
    return {
        "status": "ok",
        "app": settings.app_name,
        "environment": settings.environment_disclaimer,
        "mock_external_services": settings.mock_external_services,
    }


@router.get("/db")
async def health_db(session: DBSession) -> dict[str, str]:
    try:
        await session.execute(text("SELECT 1"))
    except Exception:
        return {"status": "degraded", "database": "unavailable"}
    return {"status": "ok", "database": "ok"}


@router.get("/redis")
async def health_redis() -> dict[str, str]:
    try:
        healthy = await get_cache().ping()
    except Exception:
        return {"status": "degraded", "redis": "unavailable"}
    return {
        "status": "ok" if healthy else "degraded",
        "redis": "ok" if healthy else "unavailable",
    }


@router.get("/providers")
async def health_providers(registry: Registry) -> dict[str, object]:
    providers = registry.all()
    statuses = await asyncio.gather(
        *(provider.health() for provider in providers), return_exceptions=True
    )
    result = {
        provider.name: (status if isinstance(status, str) else "unavailable")
        for provider, status in zip(providers, statuses, strict=True)
    }
    degraded = any(status != "ok" for status in result.values())
    return {"status": "degraded" if degraded else "ok", "providers": result}
