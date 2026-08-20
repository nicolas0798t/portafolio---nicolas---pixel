import uuid

from fastapi import APIRouter

from app.api.dependencies import Audit, ClientIP, CurrentUser, Reports
from app.models.enums import AuditAction
from app.schemas.common import APIResponse
from app.schemas.report import ReportOut, ReportRequest

router = APIRouter(prefix="/reports", tags=["reports"])


@router.post("", response_model=APIResponse[ReportOut], status_code=201)
async def create_report(
    payload: ReportRequest,
    user: CurrentUser,
    service: Reports,
    audit: Audit,
    client_ip: ClientIP,
) -> APIResponse[ReportOut]:
    """Generate a versioned report with an immutable evidence snapshot."""
    report = await service.generate(payload, user)
    await audit.record(
        action=AuditAction.REPORT_GENERATED,
        resource="report",
        user_id=user.id,
        resource_id=str(report.id),
        client_ip=client_ip,
        metadata={"report_key": str(report.report_key), "version": report.version},
    )
    return APIResponse(data=ReportOut.model_validate(report))


@router.get("/{report_id}", response_model=APIResponse[ReportOut])
async def get_report(
    report_id: uuid.UUID, user: CurrentUser, service: Reports
) -> APIResponse[ReportOut]:
    report = await service.get(report_id)
    return APIResponse(data=ReportOut.model_validate(report))
