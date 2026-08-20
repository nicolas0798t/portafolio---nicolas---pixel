from fastapi import APIRouter

from app.api.dependencies import Audit, ClientIP, Clinical, CurrentUser
from app.models.enums import AuditAction
from app.schemas.clinical import (
    ClinicalAnalysisResponse,
    ClinicalAnalyzeRequest,
    ComparisonRequest,
    ComparisonResponse,
    DifferentialRequest,
    DifferentialResponse,
)
from app.schemas.common import APIResponse

router = APIRouter(prefix="/clinical", tags=["clinical"])


@router.post("/analyze", response_model=APIResponse[ClinicalAnalysisResponse])
async def analyze(
    payload: ClinicalAnalyzeRequest,
    user: CurrentUser,
    service: Clinical,
    audit: Audit,
    client_ip: ClientIP,
) -> APIResponse[ClinicalAnalysisResponse]:
    """Grounded evidence synthesis. Never a diagnosis."""
    result = await service.analyze(payload)
    await audit.record(
        action=AuditAction.CLINICAL_ANALYSIS,
        resource="clinical",
        user_id=user.id,
        client_ip=client_ip,
        metadata={"query": payload.query, "grounded": result.grounded},
    )
    return APIResponse(data=result)


@router.post("/differential", response_model=APIResponse[DifferentialResponse])
async def differential(
    payload: DifferentialRequest,
    user: CurrentUser,
    service: Clinical,
    audit: Audit,
    client_ip: ClientIP,
) -> APIResponse[DifferentialResponse]:
    """Evidence-supported differential considerations, ranked by evidence match."""
    result = await service.differential(payload)
    await audit.record(
        action=AuditAction.CLINICAL_ANALYSIS,
        resource="differential",
        user_id=user.id,
        client_ip=client_ip,
        metadata={"findings": result.findings},
    )
    return APIResponse(data=result)


@router.post("/compare", response_model=APIResponse[ComparisonResponse])
async def compare(
    payload: ComparisonRequest,
    user: CurrentUser,
    service: Clinical,
    audit: Audit,
    client_ip: ClientIP,
) -> APIResponse[ComparisonResponse]:
    result = await service.compare(payload)
    await audit.record(
        action=AuditAction.CLINICAL_ANALYSIS,
        resource="comparison",
        user_id=user.id,
        client_ip=client_ip,
        metadata={"conditions": payload.conditions},
    )
    return APIResponse(data=result)
