"""Physician review workflow.

Only a verified physician can move a claim from PENDING_REVIEW to VALIDATED.
Validation events are immutable history and are never deleted.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    NotFoundError,
    PhysicianVerificationRequiredError,
    ValidationNotAllowedError,
)
from app.models.claim import MedicalClaim, MedicalReview, ValidationEvent
from app.models.enums import ClaimStatus, ReviewDecision, ReviewStatus
from app.models.user import Physician, User

DECISION_TO_CLAIM_STATUS = {
    ReviewDecision.APPROVE: ClaimStatus.VALIDATED,
    ReviewDecision.REJECT: ClaimStatus.REJECTED,
    ReviewDecision.REQUEST_REVISION: ClaimStatus.PENDING_REVIEW,
}

DECISION_TO_REVIEW_STATUS = {
    ReviewDecision.APPROVE: ReviewStatus.APPROVED,
    ReviewDecision.REJECT: ReviewStatus.REJECTED,
    ReviewDecision.REQUEST_REVISION: ReviewStatus.REVISION_REQUESTED,
}

REVIEWABLE_STATUSES = {
    ClaimStatus.DRAFT,
    ClaimStatus.PENDING_REVIEW,
    ClaimStatus.CONFLICTING,
}


class ReviewService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def queue(
        self, *, limit: int = 20, offset: int = 0
    ) -> tuple[list[MedicalReview], int]:
        stmt = select(MedicalReview).where(
            MedicalReview.status.in_([ReviewStatus.QUEUED, ReviewStatus.IN_REVIEW])
        )
        total = len((await self.session.execute(stmt)).scalars().all())
        rows = await self.session.execute(
            stmt.order_by(MedicalReview.priority.desc(), MedicalReview.created_at)
            .limit(limit)
            .offset(offset)
        )
        return list(rows.scalars().all()), total

    async def get(self, review_id: uuid.UUID) -> MedicalReview:
        review = await self.session.get(MedicalReview, review_id)
        if review is None:
            raise NotFoundError("Review not found", details={"review_id": str(review_id)})
        return review

    async def ensure_review_for_claim(self, claim: MedicalClaim) -> MedicalReview:
        existing = (
            (
                await self.session.execute(
                    select(MedicalReview).where(MedicalReview.claim_id == claim.id)
                )
            )
            .scalars()
            .first()
        )
        if existing is not None:
            return existing
        review = MedicalReview(claim_id=claim.id, status=ReviewStatus.QUEUED)
        self.session.add(review)
        await self.session.flush()
        return review

    async def _verified_physician(self, user: User) -> Physician:
        physician = (
            (
                await self.session.execute(
                    select(Physician).where(Physician.user_id == user.id)
                )
            )
            .scalars()
            .first()
        )
        if physician is None:
            raise PhysicianVerificationRequiredError(
                "A verified physician profile is required to validate claims."
            )
        if not physician.is_verified:
            raise PhysicianVerificationRequiredError(
                "Physician verification is not complete.",
                details={"verification_status": physician.verification_status.value},
            )
        return physician

    async def decide(
        self,
        *,
        review: MedicalReview,
        user: User,
        decision: ReviewDecision,
        comment: str | None = None,
    ) -> ValidationEvent:
        physician = await self._verified_physician(user)
        claim = await self.session.get(MedicalClaim, review.claim_id)
        if claim is None:
            raise NotFoundError("Claim not found for this review")
        if claim.status not in REVIEWABLE_STATUSES:
            raise ValidationNotAllowedError(
                "This claim is not in a reviewable state.",
                details={"status": claim.status.value},
            )

        previous_status = claim.status
        new_status = DECISION_TO_CLAIM_STATUS[decision]
        claim.status = new_status
        review.status = DECISION_TO_REVIEW_STATUS[decision]
        review.assigned_to = user.id
        if comment:
            review.notes = comment

        event = ValidationEvent(
            claim_id=claim.id,
            review_id=review.id,
            physician_id=physician.id,
            decision=decision,
            comment=comment,
            previous_status=previous_status,
            new_status=new_status,
        )
        self.session.add(event)
        await self.session.flush()
        return event

    async def history(self, claim_id: uuid.UUID) -> list[ValidationEvent]:
        rows = await self.session.execute(
            select(ValidationEvent)
            .where(ValidationEvent.claim_id == claim_id)
            .order_by(ValidationEvent.created_at)
        )
        return list(rows.scalars().all())
