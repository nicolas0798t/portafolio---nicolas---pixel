"""Multi-source evidence search and on-demand ingestion."""

import asyncio
import uuid
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import DocumentNotFoundError, MedvantaError
from app.core.logging import get_logger, log_event
from app.ingestion.pipeline import DocumentIngestionPipeline, IngestionResult
from app.models.document import Document
from app.models.enums import EvidenceStrength, IngestionPolicy
from app.providers.evidence.base import EvidenceProvider
from app.providers.registry import ProviderRegistry
from app.repositories.documents import DocumentRepository
from app.schemas.evidence import (
    EvidenceDocument,
    EvidenceSearchRequest,
    EvidenceSearchResponse,
    FullTextPayload,
    SearchResultItem,
    SourceProvenance,
)
from app.search.query_builder import expand_term
from app.search.query_normalizer import NormalizedQuery, normalize_query

logger = get_logger(__name__)

STRENGTH_BY_SCORE = (
    (0.8, EvidenceStrength.VERY_HIGH),
    (0.65, EvidenceStrength.HIGH),
    (0.45, EvidenceStrength.MODERATE),
    (0.25, EvidenceStrength.LOW),
)


def _relevance(document: EvidenceDocument, normalized: NormalizedQuery) -> float:
    haystack = f"{document.title} {document.abstract or ''}".lower()
    findings = normalized.clinical_findings or [normalized.raw_query.lower()]
    matched = 0
    for finding in findings:
        if any(term in haystack for term in expand_term(finding)):
            matched += 1
    return round(matched / max(len(findings), 1), 4)


def _dedupe_key(document: EvidenceDocument) -> str:
    for field in ("doi", "pmid", "pmcid"):
        value = getattr(document, field)
        if value:
            return f"{field}:{value.lower()}"
    return f"{document.provider}:{document.external_id}".lower()


class EvidenceService:
    def __init__(self, session: AsyncSession, registry: ProviderRegistry) -> None:
        self.session = session
        self.registry = registry
        self.documents = DocumentRepository(session)
        self.pipeline = DocumentIngestionPipeline(session)

    async def _provider_search(
        self, provider: EvidenceProvider, request: EvidenceSearchRequest
    ) -> tuple[str, list[EvidenceDocument] | None]:
        filters = request.filters.model_copy(
            update={"limit": min(request.page * request.page_size + 10, 100)}
        )
        try:
            documents = await provider.search(request.query, filters)
        except MedvantaError as error:
            log_event(
                logger,
                "provider_search_failed",
                provider=provider.name,
                code=error.code.value,
            )
            return provider.name, None
        except Exception:  # pragma: no cover - defensive
            logger.exception("provider_search_error")
            return provider.name, None
        return provider.name, documents

    async def search(
        self, request: EvidenceSearchRequest, *, ingest: bool = True
    ) -> tuple[EvidenceSearchResponse, int]:
        normalized = normalize_query(request.query)
        requested = request.sources or self.registry.enabled_names()
        providers = [
            provider
            for provider in (self.registry.get(name) for name in requested)
            if provider is not None
        ]
        unavailable = [name for name in requested if self.registry.get(name) is None]

        results = await asyncio.gather(
            *(self._provider_search(provider, request) for provider in providers)
        )

        merged: dict[str, EvidenceDocument] = {}
        queried: list[str] = []
        for name, documents in results:
            if documents is None:
                unavailable.append(name)
                continue
            queried.append(name)
            for document in documents:
                key = _dedupe_key(document)
                existing = merged.get(key)
                if existing is None or (
                    document.full_text_available and not existing.full_text_available
                ):
                    merged[key] = document

        ordered = sorted(
            merged.values(),
            key=lambda document: (
                _relevance(document, normalized),
                document.publication_date or date.min,
            ),
            reverse=True,
        )
        total = len(ordered)
        start = (request.page - 1) * request.page_size
        page_items = ordered[start : start + request.page_size]

        items: list[SearchResultItem] = []
        for document in page_items:
            stored_id: uuid.UUID | None = None
            if ingest:
                result = await self.ingest_document(document)
                stored_id = result.document_id
            score = _relevance(document, normalized)
            strength = EvidenceStrength.VERY_LOW
            for threshold, candidate in STRENGTH_BY_SCORE:
                if score >= threshold:
                    strength = candidate
                    break
            items.append(
                SearchResultItem(
                    id=stored_id,
                    title=document.title,
                    source=document.provider,
                    identifier=self._identifier(document),
                    document_type=document.document_type,
                    publication_date=document.publication_date,
                    relevance_score=score,
                    evidence_strength=strength,
                    full_text_available=document.full_text_available,
                    url=document.url,
                    license=document.license,
                    reuse_allowed=document.reuse_allowed,
                )
            )

        response = EvidenceSearchResponse(
            query=request.query,
            normalized_query=normalized.model_dump(mode="json"),
            results=items,
            sources_queried=queried,
            sources_unavailable=sorted(set(unavailable)),
        )
        return response, total

    @staticmethod
    def _identifier(document: EvidenceDocument) -> str:
        if document.pmid:
            return f"PMID:{document.pmid}"
        if document.pmcid:
            return f"PMCID:{document.pmcid}"
        if document.doi:
            return f"DOI:{document.doi}"
        return f"{document.provider.upper()}:{document.external_id}"

    async def _fetch_full_text(
        self, document: EvidenceDocument
    ) -> FullTextPayload | None:
        if not document.full_text_available:
            return None
        provider = self.registry.get(document.provider)
        if provider is None:
            return None
        try:
            return await provider.get_full_text(document.external_id)
        except MedvantaError:
            return None

    async def ingest_document(self, document: EvidenceDocument) -> IngestionResult:
        full_text = await self._fetch_full_text(document)
        return await self.pipeline.ingest(document, full_text)

    async def get_document(self, document_id: uuid.UUID) -> Document:
        document = await self.documents.get(document_id)
        if document is None:
            raise DocumentNotFoundError(
                "Document not found", details={"document_id": str(document_id)}
            )
        return document

    async def sources_for_document(
        self, document_id: uuid.UUID
    ) -> list[SourceProvenance]:
        document = await self.get_document(document_id)
        chunks = await self.documents.chunks_for_document(document_id)
        if document.ingestion_policy == IngestionPolicy.REFERENCE_ONLY:
            chunks = []
        return [
            SourceProvenance(
                source=document.provider,
                source_id=document.external_id,
                document=document.title,
                section=chunk.section,
                publication=document.journal or document.publisher,
                date=document.publication_date,
                license=document.license,
                excerpt=chunk.text,
                retrieved_at=document.retrieved_at,
                url=document.url,
            )
            for chunk in chunks
        ]
