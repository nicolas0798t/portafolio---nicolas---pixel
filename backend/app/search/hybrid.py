"""Hybrid retrieval: lexical + semantic -> merge -> dedupe -> rerank -> pack."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.evidence.scoring import PUBLICATION_TYPE_WEIGHT, SOURCE_QUALITY, recency_score
from app.models.claim import ClaimEvidence, EvidenceConflict, MedicalClaim
from app.models.document import Document, DocumentChunk
from app.providers.reranker import RerankCandidate, get_reranker
from app.schemas.clinical import (
    ClaimSummary,
    ConflictSummary,
    EvidenceChunkRef,
    EvidencePack,
)
from app.search.lexical import lexical_search
from app.search.query_builder import expand_term
from app.search.query_normalizer import NormalizedQuery
from app.search.semantic import semantic_search


def document_identifier(document: Document) -> str:
    if document.pmid:
        return f"PMID:{document.pmid}"
    if document.pmcid:
        return f"PMCID:{document.pmcid}"
    if document.doi:
        return f"DOI:{document.doi}"
    return f"{document.provider.upper()}:{document.external_id}"


class HybridRetriever:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def retrieve(
        self, normalized: NormalizedQuery, *, limit: int = 20
    ) -> list[EvidenceChunkRef]:
        terms: list[str] = []
        for finding in normalized.clinical_findings:
            terms.extend(expand_term(finding))

        lexical_hits = await lexical_search(
            self.session, normalized.raw_query, terms, limit=limit * 3
        )
        semantic_hits = await semantic_search(
            self.session, normalized.raw_query, limit=limit * 3
        )

        lexical_scores = {hit.chunk_id: hit.score for hit in lexical_hits}
        semantic_scores = {hit.chunk_id: hit.score for hit in semantic_hits}
        chunk_ids = set(lexical_scores) | set(semantic_scores)
        if not chunk_ids:
            return []

        rows = (
            await self.session.execute(
                select(DocumentChunk, Document)
                .join(Document, Document.id == DocumentChunk.document_id)
                .where(DocumentChunk.id.in_(chunk_ids))
            )
        ).all()

        candidates: list[RerankCandidate] = []
        context: dict[str, tuple[DocumentChunk, Document]] = {}
        seen_texts: set[str] = set()
        for chunk, document in rows:
            fingerprint = chunk.text.strip().lower()
            if fingerprint in seen_texts:
                continue
            seen_texts.add(fingerprint)
            context[str(chunk.id)] = (chunk, document)
            concept_matches = sum(
                1
                for finding in normalized.clinical_findings
                if finding in chunk.text.lower()
            )
            candidates.append(
                RerankCandidate(
                    chunk_id=str(chunk.id),
                    document_id=str(document.id),
                    text=chunk.text,
                    section=chunk.section,
                    lexical_score=lexical_scores.get(chunk.id, 0.0),
                    semantic_score=semantic_scores.get(chunk.id, 0.0),
                    source_quality=SOURCE_QUALITY.get(document.source_category, 0.5),
                    recency_score=recency_score(document.publication_date),
                    concept_matches=concept_matches,
                    evidence_type_score=PUBLICATION_TYPE_WEIGHT.get(
                        document.document_type, 0.2
                    ),
                )
            )

        ranked = get_reranker().rerank(normalized.clinical_findings, candidates)
        refs: list[EvidenceChunkRef] = []
        for candidate, score in ranked[:limit]:
            chunk, document = context[candidate.chunk_id]
            refs.append(
                EvidenceChunkRef(
                    chunk_id=chunk.id,
                    document_id=document.id,
                    text=chunk.text,
                    section=chunk.section,
                    subsection=chunk.subsection,
                    source=document.provider,
                    identifier=document_identifier(document),
                    document_title=document.title,
                    publication_date=document.publication_date,
                    license=document.license,
                    url=document.url,
                    score=score,
                )
            )
        return refs

    async def claims_for_chunks(self, chunk_ids: list[uuid.UUID]) -> list[MedicalClaim]:
        if not chunk_ids:
            return []
        claim_ids = (
            (
                await self.session.execute(
                    select(ClaimEvidence.claim_id).where(
                        ClaimEvidence.chunk_id.in_(chunk_ids)
                    )
                )
            )
            .scalars()
            .all()
        )
        if not claim_ids:
            return []
        result = await self.session.execute(
            select(MedicalClaim)
            .where(MedicalClaim.id.in_(set(claim_ids)))
            .order_by(MedicalClaim.evidence_score.desc())
        )
        return list(result.scalars().all())

    async def summarize_claims(self, claims: list[MedicalClaim]) -> list[ClaimSummary]:
        summaries: list[ClaimSummary] = []
        for claim in claims:
            supporting = sum(
                1
                for evidence in claim.evidence
                if evidence.relationship_type.value == "SUPPORTS"
            )
            summaries.append(
                ClaimSummary(
                    id=claim.id,
                    claim_text=claim.claim_text,
                    claim_type=claim.claim_type,
                    status=claim.status,
                    evidence_strength=claim.evidence_strength,
                    evidence_score=claim.evidence_score,
                    score_explanation=claim.score_explanation or {},
                    supporting_sources=supporting,
                    contradicting_sources=len(claim.evidence) - supporting,
                )
            )
        return summaries

    async def conflicts_for_claims(
        self, claims: list[MedicalClaim]
    ) -> list[ConflictSummary]:
        if not claims:
            return []
        result = await self.session.execute(
            select(EvidenceConflict).where(
                EvidenceConflict.claim_a.in_([claim.id for claim in claims])
            )
        )
        return [
            ConflictSummary.model_validate(conflict)
            for conflict in result.scalars().all()
        ]

    async def build_pack(
        self, normalized: NormalizedQuery, *, limit: int = 20
    ) -> EvidencePack:
        chunks = await self.retrieve(normalized, limit=limit)
        claims = await self.claims_for_chunks([chunk.chunk_id for chunk in chunks])
        summaries = await self.summarize_claims(claims)
        conflicts = await self.conflicts_for_claims(claims)

        source_metadata: list[dict[str, object]] = []
        seen_documents: set[uuid.UUID] = set()
        for chunk in chunks:
            if chunk.document_id in seen_documents:
                continue
            seen_documents.add(chunk.document_id)
            source_metadata.append(
                {
                    "document_id": str(chunk.document_id),
                    "source": chunk.source,
                    "identifier": chunk.identifier,
                    "title": chunk.document_title,
                    "publication_date": (
                        chunk.publication_date.isoformat()
                        if chunk.publication_date
                        else None
                    ),
                    "license": chunk.license,
                    "url": chunk.url,
                }
            )

        return EvidencePack(
            query=normalized.raw_query,
            clinical_concepts=normalized.clinical_findings,
            retrieved_chunks=chunks,
            source_metadata=source_metadata,
            claims=summaries,
            conflicts=conflicts,
            evidence_scores={
                summary.claim_text: {
                    "score": summary.evidence_score,
                    "strength": summary.evidence_strength.value,
                }
                for summary in summaries
            },
            generated_at=datetime.now(UTC),
        )
