"""Document processing pipeline.

RAW DOCUMENT -> VALIDATE -> NORMALIZE -> LICENSE CHECK -> DEDUPLICATE -> PARSE
-> SECTION DETECTION -> CHUNK -> ENTITY EXTRACTION -> CLAIM EXTRACTION
-> EMBEDDING -> INDEX -> KNOWLEDGE GRAPH

Every stage is a public method and can be executed independently.
"""

import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clinical.entities import get_entity_extractor
from app.core.exceptions import InvalidQueryError
from app.core.logging import get_logger, log_event
from app.evidence.claim_extraction import ExtractedClaim, extract_claims_from_text
from app.evidence.conflict import detect_conflicts
from app.evidence.scoring import EvidenceSourceInput, score_evidence
from app.ingestion.chunking import Chunk, chunk_sections
from app.ingestion.dedupe import find_existing_document
from app.ingestion.hashing import content_hash
from app.ingestion.license_policy import LicenseDecision, evaluate_license
from app.ingestion.parser import merge_sections
from app.models.claim import ClaimEvidence, MedicalClaim
from app.models.clinical import ChunkEntity, ConceptRelation
from app.models.document import (
    Document,
    DocumentChunk,
    DocumentSection,
    DocumentVersion,
)
from app.models.enums import ClaimStatus, EvidenceRelationship, IngestionPolicy
from app.models.search import EmbeddingRecord
from app.providers.embedding import get_embedding_provider
from app.repositories.concepts import ConceptRepository
from app.repositories.documents import DocumentRepository
from app.schemas.evidence import (
    DocumentSectionPayload,
    EvidenceDocument,
    FullTextPayload,
)

logger = get_logger(__name__)


@dataclass
class IngestionResult:
    document_id: uuid.UUID
    version: int
    created: bool
    updated: bool
    policy: IngestionPolicy
    license: str | None
    sections: int = 0
    chunks: int = 0
    entities: int = 0
    claims: int = 0
    embeddings: int = 0
    conflicts: int = 0
    notes: list[str] = field(default_factory=list)


class DocumentIngestionPipeline:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.documents = DocumentRepository(session)
        self.concepts = ConceptRepository(session)

    # -- stage 1 ---------------------------------------------------------
    def validate(self, document: EvidenceDocument) -> None:
        if not document.external_id:
            raise InvalidQueryError("Document is missing an external identifier")
        if not document.title.strip():
            raise InvalidQueryError("Document is missing a title")
        if not document.provider:
            raise InvalidQueryError("Document is missing a provider")

    # -- stage 2 ---------------------------------------------------------
    def normalize(
        self, document: EvidenceDocument, full_text: FullTextPayload | None
    ) -> EvidenceDocument:
        body = full_text.plain_text if full_text is not None else ""
        document.content_hash = content_hash(
            document.title, document.abstract, body, document.doi or document.external_id
        )
        return document

    # -- stage 3 ---------------------------------------------------------
    def license_check(
        self, document: EvidenceDocument, full_text: FullTextPayload | None
    ) -> LicenseDecision:
        label = (full_text.license if full_text is not None else None) or document.license
        provider_flag = (
            full_text.reuse_allowed if full_text is not None else document.reuse_allowed
        )
        return evaluate_license(label, provider_reuse_flag=provider_flag)

    # -- stage 4 ---------------------------------------------------------
    async def deduplicate(self, document: EvidenceDocument) -> Document | None:
        return await find_existing_document(self.session, document)

    # -- stage 5 / 6 -----------------------------------------------------
    def parse(
        self, document: EvidenceDocument, full_text: FullTextPayload | None
    ) -> list[DocumentSectionPayload]:
        return merge_sections(document, full_text)

    def chunk(self, sections: list[DocumentSectionPayload]) -> list[Chunk]:
        return chunk_sections(sections)

    # -- persistence -----------------------------------------------------
    async def persist_document(
        self,
        payload: EvidenceDocument,
        decision: LicenseDecision,
        existing: Document | None,
    ) -> tuple[Document, DocumentVersion, bool, bool]:
        now = datetime.now(UTC)
        if existing is None:
            document = Document(
                provider=payload.provider,
                external_id=payload.external_id,
                title=payload.title,
                authors=payload.authors,
                publication_date=payload.publication_date,
                document_type=payload.document_type,
                source_category=payload.source_category,
                abstract=payload.abstract,
                full_text_available=payload.full_text_available,
                url=payload.url,
                doi=payload.doi,
                pmid=payload.pmid,
                pmcid=payload.pmcid,
                book_id=payload.book_id,
                publisher=payload.publisher,
                journal=payload.journal,
                license=decision.license,
                reuse_allowed=decision.reuse_allowed,
                ingestion_policy=decision.policy,
                language=payload.language,
                retrieved_at=payload.retrieved_at,
                content_hash=payload.content_hash,
                current_version=1,
                source_metadata=payload.source_metadata,
            )
            await self.documents.add(document)
            version = await self.documents.add_version(
                DocumentVersion(
                    document_id=document.id,
                    version=1,
                    content_hash=payload.content_hash,
                    license=decision.license,
                    retrieved_at=payload.retrieved_at,
                    change_reason="INITIAL_INGESTION",
                    raw_metadata=payload.source_metadata,
                )
            )
            return document, version, True, False

        changed_reason = self._change_reason(existing, payload, decision)
        if changed_reason is None:
            version = await self.documents.latest_version(existing.id)
            if version is None:
                version = await self.documents.add_version(
                    DocumentVersion(
                        document_id=existing.id,
                        version=existing.current_version,
                        content_hash=existing.content_hash,
                        license=existing.license,
                        retrieved_at=existing.retrieved_at,
                        change_reason="BACKFILL",
                    )
                )
            return existing, version, False, False

        existing.current_version += 1
        existing.title = payload.title
        existing.abstract = payload.abstract
        existing.authors = payload.authors
        existing.publication_date = payload.publication_date
        existing.document_type = payload.document_type
        existing.full_text_available = payload.full_text_available
        existing.url = payload.url or existing.url
        existing.license = decision.license
        existing.reuse_allowed = decision.reuse_allowed
        existing.ingestion_policy = decision.policy
        existing.retrieved_at = now
        existing.content_hash = payload.content_hash
        existing.source_metadata = payload.source_metadata
        version = await self.documents.add_version(
            DocumentVersion(
                document_id=existing.id,
                version=existing.current_version,
                content_hash=payload.content_hash,
                license=decision.license,
                retrieved_at=now,
                change_reason=changed_reason,
                raw_metadata=payload.source_metadata,
            )
        )
        return existing, version, False, True

    @staticmethod
    def _change_reason(
        existing: Document, payload: EvidenceDocument, decision: LicenseDecision
    ) -> str | None:
        if existing.content_hash != payload.content_hash:
            return "CONTENT_CHANGED"
        if existing.license != decision.license:
            return "LICENSE_CHANGED"
        if existing.publication_date != payload.publication_date:
            return "PUBLICATION_CHANGED"
        if existing.title != payload.title:
            return "METADATA_CHANGED"
        return None

    async def store_structure(
        self,
        document: Document,
        version: DocumentVersion,
        sections: list[DocumentSectionPayload],
        chunks: list[Chunk],
    ) -> list[DocumentChunk]:
        await self.documents.replace_sections(
            version.id,
            [
                DocumentSection(
                    document_id=document.id,
                    document_version_id=version.id,
                    title=section.title[:512],
                    section_type=section.section_type,
                    order_index=section.order_index,
                    parent_title=section.parent_title,
                )
                for section in sections
            ],
        )
        stored = [
            DocumentChunk(
                document_id=document.id,
                document_version_id=version.id,
                section=chunk.section,
                subsection=chunk.subsection,
                paragraph_index=chunk.paragraph_index,
                chunk_index=chunk.chunk_index,
                content_type=chunk.content_type,
                text=chunk.text,
                token_count=chunk.token_count,
            )
            for chunk in chunks
        ]
        await self.documents.replace_chunks(version.id, stored)
        return stored

    # -- stage 7 ---------------------------------------------------------
    async def extract_entities(self, chunks: list[DocumentChunk]) -> int:
        extractor = get_entity_extractor()
        records: list[ChunkEntity] = []
        for chunk in chunks:
            for entity in extractor.extract(chunk.text):
                concept = await self.concepts.get_or_create(entity.canonical, entity.type)
                records.append(
                    ChunkEntity(
                        chunk_id=chunk.id,
                        concept_id=concept.id,
                        entity=entity.entity,
                        entity_type=entity.type,
                        start_offset=entity.start,
                        end_offset=entity.end,
                        extractor=entity.extractor,
                    )
                )
        await self.concepts.add_entities(records)
        return len(records)

    # -- stage 8 ---------------------------------------------------------
    async def extract_claims(
        self, document: Document, chunks: list[DocumentChunk]
    ) -> list[MedicalClaim]:
        claims: list[MedicalClaim] = []
        for chunk in chunks:
            for extracted in extract_claims_from_text(chunk.text):
                claim = await self._upsert_claim(document, chunk, extracted)
                if claim is not None:
                    claims.append(claim)
        return claims

    async def _upsert_claim(
        self, document: Document, chunk: DocumentChunk, extracted: ExtractedClaim
    ) -> MedicalClaim | None:
        result = await self.session.execute(
            select(MedicalClaim).where(MedicalClaim.claim_text == extracted.claim_text)
        )
        claim = result.scalars().first()
        if claim is None:
            subject = await self.concepts.get_or_create(
                extracted.subject, extracted.subject_type
            )
            obj = await self.concepts.get_or_create(
                extracted.object, extracted.object_type
            )
            claim = MedicalClaim(
                claim_text=extracted.claim_text,
                claim_type=extracted.claim_type,
                status=ClaimStatus.PENDING_REVIEW,
                subject_concept_id=subject.id,
                object_concept_id=obj.id,
            )
            self.session.add(claim)
            await self.session.flush()

        existing_evidence = (
            (
                await self.session.execute(
                    select(ClaimEvidence).where(
                        ClaimEvidence.claim_id == claim.id,
                        ClaimEvidence.chunk_id == chunk.id,
                        ClaimEvidence.relationship_type == extracted.relationship,
                    )
                )
            )
            .scalars()
            .first()
        )
        if existing_evidence is None:
            self.session.add(
                ClaimEvidence(
                    claim_id=claim.id,
                    document_id=document.id,
                    chunk_id=chunk.id,
                    relationship_type=extracted.relationship,
                    support_level=extracted.support_level,
                    excerpt=extracted.excerpt,
                )
            )
            await self.session.flush()

        await self._sync_knowledge_graph(claim, extracted)
        return claim

    # -- knowledge graph -------------------------------------------------
    async def _sync_knowledge_graph(
        self, claim: MedicalClaim, extracted: ExtractedClaim
    ) -> None:
        if claim.subject_concept_id is None or claim.object_concept_id is None:
            return
        relation = await self.concepts.find_relation(
            claim.subject_concept_id, claim.object_concept_id, extracted.relation_type
        )
        if relation is None:
            relation = ConceptRelation(
                subject_concept_id=claim.subject_concept_id,
                object_concept_id=claim.object_concept_id,
                relation_type=extracted.relation_type,
                claim_id=claim.id,
                supporting_documents=0,
                contradicting_documents=0,
            )
            self.session.add(relation)
        if extracted.relationship == EvidenceRelationship.CONTRADICTS:
            relation.contradicting_documents += 1
        else:
            relation.supporting_documents += 1
        relation.validation_status = claim.status
        await self.session.flush()

    # -- stage 9 / 10 ----------------------------------------------------
    async def generate_embeddings(self, chunks: list[DocumentChunk]) -> int:
        if not chunks:
            return 0
        provider = get_embedding_provider()
        vectors = await provider.embed_texts([chunk.text for chunk in chunks])
        records = [
            EmbeddingRecord(
                chunk_id=chunk.id,
                embedding=vector,
                model=provider.model,
                provider=provider.name,
                dimensions=len(vector),
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        self.session.add_all(records)
        await self.session.flush()
        return len(records)

    # -- scoring ---------------------------------------------------------
    async def rescore_claims(self, claims: list[MedicalClaim]) -> None:
        for claim in claims:
            rows = (
                await self.session.execute(
                    select(ClaimEvidence, Document)
                    .join(Document, Document.id == ClaimEvidence.document_id)
                    .where(ClaimEvidence.claim_id == claim.id)
                )
            ).all()
            inputs = [
                EvidenceSourceInput(
                    provider=document.provider,
                    document_type=document.document_type,
                    source_category=document.source_category,
                    publication_date=document.publication_date,
                    supports=evidence.relationship_type == EvidenceRelationship.SUPPORTS,
                )
                for evidence, document in rows
            ]
            result = score_evidence(
                inputs, physician_validated=claim.status == ClaimStatus.VALIDATED
            )
            claim.evidence_score = result.score
            claim.evidence_strength = result.strength
            claim.score_explanation = result.explanation
        await self.session.flush()

    # -- orchestration ---------------------------------------------------
    async def ingest(
        self, payload: EvidenceDocument, full_text: FullTextPayload | None = None
    ) -> IngestionResult:
        self.validate(payload)
        decision = self.license_check(payload, full_text)
        notes = [decision.reason]

        if decision.policy == IngestionPolicy.REFERENCE_ONLY:
            full_text = None
        payload = self.normalize(payload, full_text)

        existing = await self.deduplicate(payload)
        document, version, created, updated = await self.persist_document(
            payload, decision, existing
        )

        result = IngestionResult(
            document_id=document.id,
            version=version.version,
            created=created,
            updated=updated,
            policy=decision.policy,
            license=decision.license,
            notes=notes,
        )

        if not created and not updated:
            notes.append("Duplicate document: existing version reused.")
            return result

        sections = self.parse(payload, full_text)
        chunks = self.chunk(sections)
        stored_chunks = await self.store_structure(document, version, sections, chunks)
        result.sections = len(sections)
        result.chunks = len(stored_chunks)
        result.entities = await self.extract_entities(stored_chunks)
        claims = await self.extract_claims(document, stored_chunks)
        result.claims = len(claims)
        result.embeddings = await self.generate_embeddings(stored_chunks)
        await self.rescore_claims(claims)
        conflicts = await detect_conflicts(self.session, claims)
        result.conflicts = len(conflicts)
        log_event(
            logger,
            "document_ingested",
            document_id=str(document.id),
            provider=document.provider,
            policy=decision.policy.value,
            chunks=result.chunks,
            claims=result.claims,
        )
        return result
