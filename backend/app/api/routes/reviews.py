import uuid

from fastapi import APIRouter, Query

from app.api.dependencies import Audit, ClientIP, CurrentUser, Reviews, VerifiedPhysician
from app.audit.service import AuditService
from app.models.enums import AuditAction, ReviewDecision
from app.models.user import User
from app.schemas.claim import ReviewCommentRequest, ReviewOut, ValidationEventOut
from app.schemas.common import APIResponse, pagination_meta
from app.validation.review_service import ReviewService

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.get("/queue", response_model=APIResponse[list[ReviewOut]])
async def review_queue(
    user: CurrentUser,
    reviews: Reviews,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> APIResponse[list[ReviewOut]]:
    items, total = await reviews.queue(limit=page_size, offset=(page - 1) * page_size)
    return APIResponse(
        data=[ReviewOut.model_validate(item) for item in items],
        meta=pagination_meta(page, page_size, total).model_dump(),
    )


@router.get("/{review_id}", response_model=APIResponse[ReviewOut])
async def get_review(
    review_id: uuid.UUID, user: CurrentUser, reviews: Reviews
) -> APIResponse[ReviewOut]:
    review = await reviews.get(review_id)
    return APIResponse(data=ReviewOut.model_validate(review))


async def _decide(
    review_id: uuid.UUID,
    payload: ReviewCommentRequest,
    physician: User,
    reviews: ReviewService,
    audit: AuditService,
    client_ip: str | None,
    decision: ReviewDecision,
) -> APIResponse[ValidationEventOut]:
    review = await reviews.get(review_id)
    event = await reviews.decide(
        review=review,
        user=physician,
        decision=decision,
        comment=payload.comment,
    )
    await audit.record(
        action=(
            AuditAction.CLAIM_VALIDATED
            if decision == ReviewDecision.APPROVE
            else AuditAction.CLAIM_REJECTED
        ),
        resource="review",
        user_id=physician.id,
        resource_id=str(review_id),
        client_ip=client_ip,
        metadata={"decision": decision.value},
    )
    return APIResponse(data=ValidationEventOut.model_validate(event))


@router.post("/{review_id}/approve", response_model=APIResponse[ValidationEventOut])
async def approve(
    review_id: uuid.UUID,
    payload: ReviewCommentRequest,
    physician: VerifiedPhysician,
    reviews: Reviews,
    audit: Audit,
    client_ip: ClientIP,
) -> APIResponse[ValidationEventOut]:
    return await _decide(
        review_id, payload, physician, reviews, audit, client_ip, ReviewDecision.APPROVE
    )


@router.post("/{review_id}/reject", response_model=APIResponse[ValidationEventOut])
async def reject(
    review_id: uuid.UUID,
    payload: ReviewCommentRequest,
    physician: VerifiedPhysician,
    reviews: Reviews,
    audit: Audit,
    client_ip: ClientIP,
) -> APIResponse[ValidationEventOut]:
    return await _decide(
        review_id, payload, physician, reviews, audit, client_ip, ReviewDecision.REJECT
    )


@router.post(
    "/{review_id}/request-revision", response_model=APIResponse[ValidationEventOut]
)
async def request_revision(
    review_id: uuid.UUID,
    payload: ReviewCommentRequest,
    physician: VerifiedPhysician,
    reviews: Reviews,
    audit: Audit,
    client_ip: ClientIP,
) -> APIResponse[ValidationEventOut]:
    return await _decide(
        review_id,
        payload,
        physician,
        reviews,
        audit,
        client_ip,
        ReviewDecision.REQUEST_REVISION,
    )
