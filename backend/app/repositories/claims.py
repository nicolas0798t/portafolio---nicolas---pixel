import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.claim import ClaimEvidence, EvidenceConflict, MedicalClaim
from app.models.document import Document, DocumentChunk
from app.models.enums import ClaimStatus

EvidenceRow = tuple[ClaimEvidence, Document, DocumentChunk | None]


class ClaimRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, claim_id: uuid.UUID) -> MedicalClaim | None:
        return await self.session.get(MedicalClaim, claim_id)

    async def list_claims(
        self,
        *,
        status: ClaimStatus | None = None,
        search: str | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> tuple[list[MedicalClaim], int]:
        stmt = select(MedicalClaim)
        if status is not None:
            stmt = stmt.where(MedicalClaim.status == status)
        if search:
            stmt = stmt.where(MedicalClaim.claim_text.ilike(f"%{search}%"))
        total = len((await self.session.execute(stmt)).scalars().all())
        rows = await self.session.execute(
            stmt.order_by(MedicalClaim.evidence_score.desc()).limit(limit).offset(offset)
        )
        return list(rows.scalars().all()), total

    async def evidence_rows(self, claim_id: uuid.UUID) -> list[EvidenceRow]:
        rows = await self.session.execute(
            select(ClaimEvidence, Document, DocumentChunk)
            .join(Document, Document.id == ClaimEvidence.document_id)
            .outerjoin(DocumentChunk, DocumentChunk.id == ClaimEvidence.chunk_id)
            .where(ClaimEvidence.claim_id == claim_id)
        )
        return list(rows.all())

    async def claims_for_concepts(
        self, subject_id: uuid.UUID, object_ids: list[uuid.UUID]
    ) -> list[MedicalClaim]:
        if not object_ids:
            return []
        rows = await self.session.execute(
            select(MedicalClaim).where(
                MedicalClaim.subject_concept_id == subject_id,
                MedicalClaim.object_concept_id.in_(object_ids),
            )
        )
        return list(rows.scalars().all())

    async def conflicts_for_claim(self, claim_id: uuid.UUID) -> list[EvidenceConflict]:
        rows = await self.session.execute(
            select(EvidenceConflict).where(EvidenceConflict.claim_a == claim_id)
        )
        return list(rows.scalars().all())
