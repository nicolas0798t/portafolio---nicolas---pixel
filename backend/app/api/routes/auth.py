from datetime import UTC, datetime

from fastapi import APIRouter
from sqlalchemy import select

from app.api.dependencies import Audit, ClientIP, CurrentUser, DBSession
from app.core.exceptions import AuthenticationRequiredError, ForbiddenError
from app.core.security import create_access_token, verify_password
from app.models.enums import AuditAction, UserStatus
from app.models.user import User
from app.schemas.auth import LoginRequest, TokenResponse, UserResponse
from app.schemas.common import APIResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=APIResponse[TokenResponse])
async def login(
    payload: LoginRequest,
    session: DBSession,
    audit: Audit,
    client_ip: ClientIP,
) -> APIResponse[TokenResponse]:
    """Authenticate a healthcare professional account and issue a JWT."""
    user = (
        (await session.execute(select(User).where(User.email == payload.email)))
        .scalars()
        .first()
    )
    if user is None or not verify_password(payload.password, user.password_hash):
        raise AuthenticationRequiredError("Invalid email or password")
    if user.status != UserStatus.ACTIVE:
        raise ForbiddenError(
            "This account is not active", details={"status": user.status.value}
        )

    token, expires_at = create_access_token(user.email, role=user.role.value)
    user.last_login = datetime.now(UTC)
    await audit.record(
        action=AuditAction.LOGIN,
        resource="user",
        user_id=user.id,
        resource_id=str(user.id),
        client_ip=client_ip,
    )
    return APIResponse(
        data=TokenResponse(access_token=token, expires_at=expires_at),
        meta={"role": user.role.value},
    )


@router.post("/logout", response_model=APIResponse[dict])
async def logout(
    user: CurrentUser, audit: Audit, client_ip: ClientIP
) -> APIResponse[dict]:
    """Record the logout. Tokens are stateless and expire on their own."""
    await audit.record(
        action=AuditAction.LOGOUT,
        resource="user",
        user_id=user.id,
        resource_id=str(user.id),
        client_ip=client_ip,
    )
    return APIResponse(data={"status": "logged_out"})


@router.get("/me", response_model=APIResponse[UserResponse])
async def me(user: CurrentUser) -> APIResponse[UserResponse]:
    profile = user.physician_profile
    return APIResponse(
        data=UserResponse.model_validate(user),
        meta={
            "verified_physician": bool(profile and profile.is_verified),
        },
    )
