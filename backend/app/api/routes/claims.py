import uuid

from fastapi import APIRouter, Query

from app.api.dependencies import (
    Audit,
    ClientIP,
    CurrentUser,
    DBSession,
    Reviews,
    VerifiedPhysician,
)
from app.core.exceptions import NotFoundError
from app.models.enums import AuditAction, ClaimStatus, ReviewDecision
from app.repositories.claims import ClaimRepository
from app.schemas.claim import (
    ClaimDetail,
    ClaimEvidenceOut,
    ClaimOut,
    ReviewDecisionRequest,
    ValidationEventOut,
)
from app.schemas.common import APIResponse, pagination_meta
from app.schemas.evidence import Citation
from app.search.hybrid import document_identifier

router = APIRouter(prefix="/claims", tags=["claims"])


@router.get("", response_model=APIResponse[list[ClaimOut]])
async def list_claims(
    user: CurrentUser,
    session: DBSession,
    status: ClaimStatus | None = Query(default=None),
    search: str | None = Query(default=None, max_length=200),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> APIResponse[list[ClaimOut]]:
    repository = ClaimRepository(session)
    claims, total = await repository.list_claims(
        status=status,
        search=search,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return APIResponse(
        data=[ClaimOut.model_validate(claim) for claim in claims],
        meta=pagination_meta(page, page_size, total).model_dump(),
    )


@router.get("/{claim_id}", response_model=APIResponse[ClaimDetail])
async def get_claim(
    claim_id: uuid.UUID, user: CurrentUser, session: DBSession
) -> APIResponse[ClaimDetail]:
    repository = ClaimRepository(session)
    claim = await repository.get(claim_id)
    if claim is None:
        raise NotFoundError("Claim not found", details={"claim_id": str(claim_id)})

    rows = await repository.evidence_rows(claim_id)
    citations = [
        Citation(
            index=index,
            source_name=document.provider,
            document_title=document.title,
            identifier=document_identifier(document),
            section=chunk.section if chunk else None,
            url=document.url,
            publication_date=document.publication_date,
            excerpt=evidence.excerpt,
            document_id=document.id,
            chunk_id=chunk.id if chunk else None,
        )
        for index, (evidence, document, chunk) in enumerate(rows, start=1)
    ]
    conflicts = await repository.conflicts_for_claim(claim_id)
    detail = ClaimDetail(
        **ClaimOut.model_validate(claim).model_dump(),
        evidence=[ClaimEvidenceOut.model_validate(row[0]) for row in rows],
        citations=citations,
        conflicts=[conflict.id for conflict in conflicts],
    )
    return APIResponse(data=detail)


@router.post("/{claim_id}/review", response_model=APIResponse[ValidationEventOut])
async def review_claim(
    claim_id: uuid.UUID,
    payload: ReviewDecisionRequest,
    physician: VerifiedPhysician,
    session: DBSession,
    reviews: Reviews,
    audit: Audit,
    client_ip: ClientIP,
) -> APIResponse[ValidationEventOut]:
    """Only a verified physician can validate or reject a medical claim."""
    repository = ClaimRepository(session)
    claim = await repository.get(claim_id)
    if claim is None:
        raise NotFoundError("Claim not found", details={"claim_id": str(claim_id)})

    review = await reviews.ensure_review_for_claim(claim)
    event = await reviews.decide(
        review=review,
        user=physician,
        decision=payload.decision,
        comment=payload.comment,
    )
    await audit.record(
        action=(
            AuditAction.CLAIM_VALIDATED
            if payload.decision == ReviewDecision.APPROVE
            else AuditAction.CLAIM_REJECTED
        ),
        resource="claim",
        user_id=physician.id,
        resource_id=str(claim_id),
        client_ip=client_ip,
        metadata={"decision": payload.decision.value},
    )
    return APIResponse(data=ValidationEventOut.model_validate(event))


@router.get("/{claim_id}/history", response_model=APIResponse[list[ValidationEventOut]])
async def claim_history(
    claim_id: uuid.UUID, user: CurrentUser, reviews: Reviews
) -> APIResponse[list[ValidationEventOut]]:
    events = await reviews.history(claim_id)
    return APIResponse(
        data=[ValidationEventOut.model_validate(event) for event in events]
    )
