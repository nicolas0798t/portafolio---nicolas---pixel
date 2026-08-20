import uuid

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import Audit, require_roles
from app.models.enums import AuditAction, UserRole
from app.models.user import User
from app.schemas.audit import AuditLogOut
from app.schemas.common import APIResponse, pagination_meta

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("", response_model=APIResponse[list[AuditLogOut]])
async def list_audit_logs(
    audit: Audit,
    user: User = Depends(require_roles(UserRole.ADMIN, UserRole.REVIEWER)),
    action: AuditAction | None = Query(default=None),
    user_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
) -> APIResponse[list[AuditLogOut]]:
    entries, total = await audit.list_entries(
        action=action,
        user_id=user_id,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return APIResponse(
        data=[AuditLogOut.model_validate(entry) for entry in entries],
        meta=pagination_meta(page, page_size, total).model_dump(),
    )
