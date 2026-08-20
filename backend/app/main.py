"""MEDVANTA — Clinical Evidence Intelligence backend.

Research / Development Environment. This system is clinical decision support
over biomedical literature; it is not a diagnostic device and is not clinically
certified.
"""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from app.api.middleware import (
    RateLimitMiddleware,
    RequestContextMiddleware,
    SecureHeadersMiddleware,
)
from app.api.routes import (
    audit,
    auth,
    claims,
    clinical,
    evidence,
    health,
    knowledge,
    reports,
    reviews,
)
from app.core.config import settings
from app.core.exceptions import ErrorCode, MedvantaError
from app.core.logging import configure_logging, get_logger, log_event
from app.db.session import dispose_engine
from app.providers.registry import get_provider_registry

logger = get_logger("app.main")

DESCRIPTION = """
MEDVANTA retrieves, structures, compares and cites biomedical evidence for
healthcare professionals.

**Safety rules enforced by this API**

* No evidence -> `INSUFFICIENT_EVIDENCE` instead of a medical statement.
* No source -> no medical fact: every claim keeps full provenance.
* The LLM only interprets retrieved evidence; it never acts as a source.
* Clinical responses are decision support, never a confirmed diagnosis.
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    log_event(
        logger,
        "startup",
        app_env=settings.app_env,
        mock_external_services=settings.mock_external_services,
        providers=get_provider_registry().enabled_names(),
    )
    yield
    await get_provider_registry().aclose()
    await dispose_engine()
    log_event(logger, "shutdown")


def error_response(
    status_code: int, code: str, message: str, details: dict[str, object]
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"error": {"code": code, "message": message, "details": details}},
    )


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.app_name,
        description=DESCRIPTION,
        summary=settings.app_tagline,
        version="1.0.0",
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
        expose_headers=["X-Request-ID"],
    )
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(SecureHeadersMiddleware)
    app.add_middleware(RequestContextMiddleware)

    @app.exception_handler(MedvantaError)
    async def medvanta_error_handler(
        request: Request, exc: MedvantaError
    ) -> JSONResponse:
        return error_response(exc.status_code, exc.code.value, exc.message, exc.details)

    @app.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return error_response(
            422,
            ErrorCode.INVALID_QUERY.value,
            "The request payload is invalid.",
            {"errors": exc.errors()},
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_error_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        code = {
            401: ErrorCode.AUTHENTICATION_REQUIRED,
            403: ErrorCode.FORBIDDEN,
            404: ErrorCode.DOCUMENT_NOT_FOUND,
            429: ErrorCode.RATE_LIMITED,
        }.get(exc.status_code, ErrorCode.INTERNAL_ERROR)
        return error_response(exc.status_code, code.value, str(exc.detail), {})

    @app.exception_handler(Exception)
    async def unhandled_error_handler(request: Request, exc: Exception) -> JSONResponse:
        log_event(
            logger,
            "unhandled_error",
            level=logging.ERROR,
            path=request.url.path,
            error_type=type(exc).__name__,
        )
        return error_response(
            500,
            ErrorCode.INTERNAL_ERROR.value,
            "An unexpected error occurred.",
            {},
        )

    app.include_router(health.router)
    prefix = settings.api_v1_prefix
    for module in (auth, evidence, clinical, knowledge, claims, reviews, reports, audit):
        app.include_router(module.router, prefix=prefix)

    @app.get("/", tags=["meta"])
    async def root() -> dict[str, str]:
        return {
            "name": settings.app_name,
            "tagline": settings.app_tagline,
            "environment": settings.environment_disclaimer,
            "docs": "/docs",
        }

    return app


app = create_app()
