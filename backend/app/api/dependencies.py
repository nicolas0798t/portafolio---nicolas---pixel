"""FastAPI dependencies: sessions, authentication, RBAC, providers."""

from collections.abc import AsyncIterator, Callable, Coroutine
from typing import Annotated, Any

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit.service import AuditService
from app.core.exceptions import (
    AuthenticationRequiredError,
    ForbiddenError,
    PhysicianVerificationRequiredError,
)
from app.core.security import decode_access_token
from app.db.session import get_db_session
from app.models.enums import UserRole, UserStatus
from app.models.user import Physician, User
from app.providers.llm import get_llm_provider
from app.providers.llm.base import LLMProvider
from app.providers.registry import ProviderRegistry, get_provider_registry
from app.reports.service import ReportService
from app.services.clinical_service import ClinicalService
from app.services.evidence_service import EvidenceService
from app.validation.review_service import ReviewService

bearer_scheme = HTTPBearer(auto_error=False)


async def db_session() -> AsyncIterator[AsyncSession]:
    async for session in get_db_session():
        yield session


DBSession = Annotated[AsyncSession, Depends(db_session)]


def provider_registry() -> ProviderRegistry:
    return get_provider_registry()


Registry = Annotated[ProviderRegistry, Depends(provider_registry)]


def llm_provider() -> LLMProvider:
    return get_llm_provider()


LLM = Annotated[LLMProvider, Depends(llm_provider)]


async def current_user(
    session: DBSession,
    credentials: Annotated[
        HTTPAuthorizationCredentials | None, Depends(bearer_scheme)
    ] = None,
) -> User:
    if credentials is None or not credentials.credentials:
        raise AuthenticationRequiredError("Authentication is required")
    payload = decode_access_token(credentials.credentials)
    subject = payload.get("sub")
    if not isinstance(subject, str):
        raise AuthenticationRequiredError("Invalid access token")
    user = (
        (await session.execute(select(User).where(User.email == subject)))
        .scalars()
        .first()
    )
    if user is None:
        raise AuthenticationRequiredError("Unknown account")
    if user.status != UserStatus.ACTIVE:
        raise ForbiddenError(
            "This account is not active", details={"status": user.status.value}
        )
    return user


CurrentUser = Annotated[User, Depends(current_user)]


def require_roles(
    *roles: UserRole,
) -> Callable[[User], Coroutine[Any, Any, User]]:
    allowed = set(roles)

    async def dependency(user: CurrentUser) -> User:
        if user.role not in allowed and user.role != UserRole.ADMIN:
            raise ForbiddenError(
                "Your role is not allowed to perform this action",
                details={"role": user.role.value},
            )
        return user

    return dependency


async def verified_physician(session: DBSession, user: CurrentUser) -> User:
    if user.role not in (UserRole.PHYSICIAN, UserRole.REVIEWER, UserRole.ADMIN):
        raise PhysicianVerificationRequiredError(
            "Only verified physicians can validate medical claims",
            details={"role": user.role.value},
        )
    physician = (
        (await session.execute(select(Physician).where(Physician.user_id == user.id)))
        .scalars()
        .first()
    )
    if physician is None or not physician.is_verified:
        raise PhysicianVerificationRequiredError(
            "A verified physician profile is required to validate medical claims"
        )
    return user


VerifiedPhysician = Annotated[User, Depends(verified_physician)]


def audit_service(session: DBSession) -> AuditService:
    return AuditService(session)


Audit = Annotated[AuditService, Depends(audit_service)]


def evidence_service(session: DBSession, registry: Registry) -> EvidenceService:
    return EvidenceService(session, registry)


Evidence = Annotated[EvidenceService, Depends(evidence_service)]


def clinical_service(session: DBSession, registry: Registry) -> ClinicalService:
    return ClinicalService(session, registry)


Clinical = Annotated[ClinicalService, Depends(clinical_service)]


def review_service(session: DBSession) -> ReviewService:
    return ReviewService(session)


Reviews = Annotated[ReviewService, Depends(review_service)]


def report_service(session: DBSession, registry: Registry) -> ReportService:
    return ReportService(session, registry)


Reports = Annotated[ReportService, Depends(report_service)]


def client_ip(request: Request) -> str | None:
    return request.client.host if request.client else None


ClientIP = Annotated[str | None, Depends(client_ip)]
