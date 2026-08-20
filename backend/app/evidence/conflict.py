"""Conflict detection.

A conflict is recorded whenever independent sources disagree about the same
claim. Clinically relevant conflicts are never resolved automatically: they are
surfaced with both sides of the evidence.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.claim import ClaimEvidence, EvidenceConflict, MedicalClaim
from app.models.document import Document
from app.models.enums import (
    ClaimStatus,
    ConflictStatus,
    ConflictType,
    EvidenceRelationship,
)


@dataclass(frozen=True)
class EvidenceSide:
    document_id: uuid.UUID
    identifier: str
    excerpt: str


def _identifier(document: Document) -> str:
    if document.pmid:
        return f"PMID:{document.pmid}"
    if document.pmcid:
        return f"PMCID:{document.pmcid}"
    if document.doi:
        return f"DOI:{document.doi}"
    return f"{document.provider.upper()}:{document.external_id}"


async def detect_conflicts_for_claim(
    session: AsyncSession, claim: MedicalClaim
) -> list[EvidenceConflict]:
    """Flag claims whose evidence set contains supporting and refuting sources."""
    evidence_rows = (
        await session.execute(
            select(ClaimEvidence, Document)
            .join(Document, Document.id == ClaimEvidence.document_id)
            .where(ClaimEvidence.claim_id == claim.id)
        )
    ).all()

    supporting = [
        (evidence, document)
        for evidence, document in evidence_rows
        if evidence.relationship_type == EvidenceRelationship.SUPPORTS
    ]
    contradicting = [
        (evidence, document)
        for evidence, document in evidence_rows
        if evidence.relationship_type == EvidenceRelationship.CONTRADICTS
    ]
    if not supporting or not contradicting:
        return []

    existing = (
        (
            await session.execute(
                select(EvidenceConflict).where(EvidenceConflict.claim_a == claim.id)
            )
        )
        .scalars()
        .all()
    )
    if existing:
        return list(existing)

    support_evidence, support_document = supporting[0]
    refute_evidence, refute_document = contradicting[0]
    conflict = EvidenceConflict(
        claim_a=claim.id,
        claim_b=None,
        source_a=_identifier(support_document),
        source_b=_identifier(refute_document),
        conflict_type=ConflictType.DIRECT_CONTRADICTION,
        detected_at=datetime.now(UTC),
        resolution_status=ConflictStatus.OPEN,
        details={
            "claim_text": claim.claim_text,
            "supporting_excerpt": support_evidence.excerpt,
            "contradicting_excerpt": refute_evidence.excerpt,
            "supporting_sources": len(supporting),
            "contradicting_sources": len(contradicting),
            "resolution_note": (
                "Conflicting evidence is reported, never resolved automatically."
            ),
        },
    )
    session.add(conflict)
    if claim.status in {ClaimStatus.DRAFT, ClaimStatus.PENDING_REVIEW}:
        claim.status = ClaimStatus.CONFLICTING
    await session.flush()
    return [conflict]


async def detect_conflicts(
    session: AsyncSession, claims: list[MedicalClaim]
) -> list[EvidenceConflict]:
    conflicts: list[EvidenceConflict] = []
    for claim in claims:
        conflicts.extend(await detect_conflicts_for_claim(session, claim))
    return conflicts
