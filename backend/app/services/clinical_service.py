"""Clinical decision-support services: analyze, differential, compare.

Nothing here produces a diagnosis. Every response carries safety metadata and
is derived from retrieved evidence with explicit provenance.
"""

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.exceptions import InsufficientEvidenceError
from app.evidence.citation import citation_service
from app.evidence.grounding import GroundingValidator
from app.models.claim import MedicalClaim
from app.models.clinical import ConceptRelation
from app.models.enums import EntityType, EvidenceRelationship, EvidenceStrength
from app.providers.llm import get_llm_provider
from app.providers.registry import ProviderRegistry
from app.repositories.claims import ClaimRepository
from app.repositories.concepts import ConceptRepository
from app.schemas.clinical import (
    PHYSICIAN_ASSESSMENT_WARNING,
    ClinicalAnalysisResponse,
    ClinicalAnalyzeRequest,
    ComparisonFindingRow,
    ComparisonRequest,
    ComparisonResponse,
    ConflictSummary,
    DifferentialItem,
    DifferentialRequest,
    DifferentialResponse,
    EvidencePack,
)
from app.schemas.evidence import Citation, EvidenceSearchRequest
from app.search.hybrid import HybridRetriever, document_identifier
from app.search.query_normalizer import NormalizedQuery, normalize_query
from app.services.evidence_service import EvidenceService

STRENGTH_THRESHOLDS = (
    (0.80, EvidenceStrength.VERY_HIGH),
    (0.65, EvidenceStrength.HIGH),
    (0.45, EvidenceStrength.MODERATE),
    (0.25, EvidenceStrength.LOW),
)

SUPPORT_LABELS = {
    "SUPPORTED": "SUPPORTED",
    "LIMITED": "LIMITED",
    "CONFLICTING": "CONFLICTING",
    "NO_EVIDENCE": "NO_EVIDENCE",
}


def strength_for(score: float) -> EvidenceStrength:
    for threshold, strength in STRENGTH_THRESHOLDS:
        if score >= threshold:
            return strength
    return EvidenceStrength.VERY_LOW


@dataclass
class ConditionEvidence:
    condition: str
    concept_id: uuid.UUID
    matching_findings: list[str]
    supporting_sources: int
    contradicting_sources: int
    claims: list[MedicalClaim]


class ClinicalService:
    def __init__(self, session: AsyncSession, registry: ProviderRegistry) -> None:
        self.session = session
        self.registry = registry
        self.retriever = HybridRetriever(session)
        self.concepts = ConceptRepository(session)
        self.claims = ClaimRepository(session)
        self.evidence = EvidenceService(session, registry)
        self.grounding = GroundingValidator()

    # -- shared helpers --------------------------------------------------
    async def ensure_evidence(self, query: str, sources: list[str]) -> None:
        """Retrieve and ingest external evidence for a query before analysis."""
        await self.evidence.search(
            EvidenceSearchRequest(query=query, sources=sources, page=1, page_size=20)
        )

    async def build_pack(
        self, normalized: NormalizedQuery, *, max_chunks: int
    ) -> EvidencePack:
        pack = await self.retriever.build_pack(normalized, limit=max_chunks)
        distinct_documents = {chunk.document_id for chunk in pack.retrieved_chunks}
        if len(distinct_documents) < settings.min_evidence_documents:
            raise InsufficientEvidenceError(
                "No reliable evidence was found for this query.",
                details={
                    "query": normalized.raw_query,
                    "documents_found": len(distinct_documents),
                    "documents_required": settings.min_evidence_documents,
                },
            )
        return pack

    async def citations_for_claim(
        self, claim: MedicalClaim, start_index: int = 1
    ) -> list[Citation]:
        rows = await self.claims.evidence_rows(claim.id)
        citations: list[Citation] = []
        for offset, (evidence, document, chunk) in enumerate(rows):
            citations.append(
                Citation(
                    index=start_index + offset,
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
            )
        return citations

    # -- analyze ---------------------------------------------------------
    async def analyze(self, request: ClinicalAnalyzeRequest) -> ClinicalAnalysisResponse:
        normalized = normalize_query(request.query)
        await self.ensure_evidence(request.query, request.sources)
        pack = await self.build_pack(normalized, max_chunks=request.max_chunks)

        citations = citation_service.for_pack(pack)
        citation_service.validate(citations, pack)

        llm = get_llm_provider()
        generation = await llm.summarize_evidence(pack)
        if generation.text.strip() == "INSUFFICIENT_EVIDENCE":
            raise InsufficientEvidenceError(
                "No reliable evidence was found for this query.",
                details={"query": request.query},
            )

        result = self.grounding.validate(generation.text, pack, citations)
        warnings = [PHYSICIAN_ASSESSMENT_WARNING]
        summary = generation.text
        if not result.grounded:
            summary = self.grounding.strip_ungrounded(result)
            if not summary:
                raise InsufficientEvidenceError(
                    "The generated response could not be grounded in the "
                    "retrieved evidence.",
                    details={"unsupported_claims": result.unsupported_claims},
                )
            warnings.append(
                f"{len(result.unsupported_claims)} ungrounded statement(s) were "
                "removed from the response."
            )
        if pack.conflicts:
            warnings.append(
                "Conflicting evidence was detected and is reported without "
                "automatic resolution."
            )

        return ClinicalAnalysisResponse(
            query=request.query,
            findings=normalized.clinical_findings,
            summary=summary,
            grounded=result.grounded,
            claims=pack.claims,
            conflicts=pack.conflicts,
            citations=citations,
            warnings=warnings,
            generation={
                "llm_provider": generation.provider,
                "model": generation.model,
                "model_version": generation.model_version,
                "temperature": generation.temperature,
                "prompt_key": generation.prompt_key,
                "prompt_version": generation.prompt_version,
                "unsupported_claims": result.unsupported_claims,
            },
        )

    # -- differential ----------------------------------------------------
    async def _finding_concept_ids(self, findings: list[str]) -> dict[uuid.UUID, str]:
        mapping: dict[uuid.UUID, str] = {}
        for finding in findings:
            for entity_type in (
                EntityType.SYMPTOM,
                EntityType.CLINICAL_SIGN,
                EntityType.LABORATORY_FINDING,
            ):
                concept = await self.concepts.find(finding, entity_type)
                if concept is not None:
                    mapping[concept.id] = finding
                    break
        return mapping

    async def _condition_candidates(self, findings: list[str]) -> list[ConditionEvidence]:
        finding_concepts = await self._finding_concept_ids(findings)
        relations = await self.concepts.relations_by_objects(
            list(finding_concepts.keys())
        )
        grouped: dict[uuid.UUID, list[ConceptRelation]] = {}
        for relation in relations:
            grouped.setdefault(relation.subject_concept_id, []).append(relation)

        candidates: list[ConditionEvidence] = []
        for subject_id, subject_relations in grouped.items():
            subject = await self.concepts.get(subject_id)
            if subject is None or subject.entity_type != EntityType.DISEASE:
                continue
            matching = sorted(
                {
                    finding_concepts[relation.object_concept_id]
                    for relation in subject_relations
                    if relation.object_concept_id in finding_concepts
                    and relation.supporting_documents > 0
                }
            )
            claims = await self.claims.claims_for_concepts(
                subject_id, [relation.object_concept_id for relation in subject_relations]
            )
            candidates.append(
                ConditionEvidence(
                    condition=subject.canonical_name,
                    concept_id=subject_id,
                    matching_findings=matching,
                    supporting_sources=sum(
                        relation.supporting_documents for relation in subject_relations
                    ),
                    contradicting_sources=sum(
                        relation.contradicting_documents for relation in subject_relations
                    ),
                    claims=claims,
                )
            )
        return candidates

    async def differential(self, request: DifferentialRequest) -> DifferentialResponse:
        query = request.query or " ".join(request.findings)
        normalized = normalize_query(query)
        await self.ensure_evidence(query, self.registry.enabled_names())
        # Ensures the differential is computed over ingested evidence only.
        await self.build_pack(normalized, max_chunks=30)

        findings = normalized.clinical_findings
        candidates = await self._condition_candidates(findings)
        if not candidates:
            raise InsufficientEvidenceError(
                "No evidence-supported condition could be derived from these findings.",
                details={"findings": findings},
            )

        items: list[DifferentialItem] = []
        conflicts: list[ConflictSummary] = []
        all_citations: list[Citation] = []
        for candidate in candidates:
            if not candidate.matching_findings:
                continue
            coverage = len(candidate.matching_findings) / max(len(findings), 1)
            claim_scores = [claim.evidence_score for claim in candidate.claims] or [0.0]
            average_claim_score = sum(claim_scores) / len(claim_scores)
            match_score = round(0.6 * coverage + 0.4 * average_claim_score, 4)

            citations: list[Citation] = []
            conflicting_sources = 0
            for claim in candidate.claims:
                claim_citations = await self.citations_for_claim(
                    claim, start_index=len(all_citations) + len(citations) + 1
                )
                citations.extend(claim_citations)
                claim_conflicts = await self.claims.conflicts_for_claim(claim.id)
                conflicting_sources += len(claim_conflicts)
                conflicts.extend(
                    ConflictSummary.model_validate(conflict)
                    for conflict in claim_conflicts
                )
            all_citations.extend(citations)

            items.append(
                DifferentialItem(
                    condition=candidate.condition,
                    condition_concept_id=candidate.concept_id,
                    evidence_strength=strength_for(match_score),
                    evidence_match_score=match_score,
                    matching_findings=candidate.matching_findings,
                    missing_findings=[
                        finding
                        for finding in findings
                        if finding not in candidate.matching_findings
                    ],
                    supporting_sources=candidate.supporting_sources,
                    contradicting_sources=candidate.contradicting_sources,
                    conflicting_sources=conflicting_sources,
                    citations=citations,
                )
            )

        if not items:
            raise InsufficientEvidenceError(
                "No evidence-supported condition could be derived from these findings.",
                details={"findings": findings},
            )

        items.sort(key=lambda item: item.evidence_match_score, reverse=True)
        warnings = [
            "Clinical assessment required",
            PHYSICIAN_ASSESSMENT_WARNING,
            "evidence_match_score reflects evidence coverage, not diagnostic "
            "probability.",
        ]
        if conflicts:
            warnings.append("Conflicting evidence detected for one or more conditions.")

        return DifferentialResponse(
            query=query,
            findings=findings,
            differential=items[: request.max_conditions],
            conflicts=conflicts,
            citations=all_citations,
            warnings=warnings,
        )

    # -- comparison ------------------------------------------------------
    async def compare(self, request: ComparisonRequest) -> ComparisonResponse:
        query = " ".join([*request.conditions, *request.findings])
        await self.ensure_evidence(query, self.registry.enabled_names())

        findings = request.findings
        if not findings:
            normalized = normalize_query(" ".join(request.conditions))
            findings = [
                finding
                for finding in normalized.clinical_findings
                if finding not in request.conditions
            ]

        rows: list[ComparisonFindingRow] = []
        conflicts: list[ConflictSummary] = []
        citation_index = 1
        for finding in findings:
            conditions_map: dict[str, str] = {}
            evidence_map: dict[str, list[Citation]] = {}
            for condition in request.conditions:
                subject = await self.concepts.find(condition.lower(), EntityType.DISEASE)
                finding_concepts = await self._finding_concept_ids([finding])
                if subject is None or not finding_concepts:
                    conditions_map[condition] = SUPPORT_LABELS["NO_EVIDENCE"]
                    evidence_map[condition] = []
                    continue
                claims = await self.claims.claims_for_concepts(
                    subject.id, list(finding_concepts.keys())
                )
                citations: list[Citation] = []
                supports = 0
                contradicts = 0
                for claim in claims:
                    for evidence, document, chunk in await self.claims.evidence_rows(
                        claim.id
                    ):
                        if evidence.relationship_type == EvidenceRelationship.SUPPORTS:
                            supports += 1
                        elif (
                            evidence.relationship_type == EvidenceRelationship.CONTRADICTS
                        ):
                            contradicts += 1
                        citations.append(
                            Citation(
                                index=citation_index,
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
                        )
                        citation_index += 1
                    conflicts.extend(
                        ConflictSummary.model_validate(conflict)
                        for conflict in await self.claims.conflicts_for_claim(claim.id)
                    )

                if supports and contradicts:
                    label = SUPPORT_LABELS["CONFLICTING"]
                elif supports >= 2:
                    label = SUPPORT_LABELS["SUPPORTED"]
                elif supports == 1:
                    label = SUPPORT_LABELS["LIMITED"]
                else:
                    label = SUPPORT_LABELS["NO_EVIDENCE"]
                conditions_map[condition] = label
                evidence_map[condition] = citations

            rows.append(
                ComparisonFindingRow(
                    finding=finding, conditions=conditions_map, evidence=evidence_map
                )
            )

        if not rows:
            raise InsufficientEvidenceError(
                "No comparable findings were provided.",
                details={"conditions": request.conditions},
            )

        return ComparisonResponse(
            conditions=request.conditions,
            findings=rows,
            conflicts=conflicts,
            warnings=[PHYSICIAN_ASSESSMENT_WARNING],
        )
