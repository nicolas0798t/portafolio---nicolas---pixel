"""Background jobs.

Each task owns its own database session and provider registry; nothing here
depends on the HTTP layer.
"""

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import TypeVar

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging import get_logger, log_event
from app.db.session import get_session_factory
from app.evidence.conflict import detect_conflicts
from app.ingestion.license_policy import evaluate_license
from app.ingestion.pipeline import DocumentIngestionPipeline
from app.models.claim import ClaimEvidence, MedicalClaim
from app.models.document import Document, DocumentChunk
from app.models.enums import ClaimStatus
from app.models.search import EmbeddingRecord
from app.providers.embedding import get_embedding_provider
from app.providers.registry import get_provider_registry
from app.schemas.evidence import EvidenceSearchRequest, SearchFilters
from app.services.evidence_service import EvidenceService
from app.workers.celery_app import celery_app

logger = get_logger(__name__)

T = TypeVar("T")

STALE_AFTER = timedelta(days=365)
INDEX_BATCH_SIZE = 64
SYNC_QUERIES = ("fever headache rash", "sepsis early recognition")


def run_async(factory: Callable[[AsyncSession], Awaitable[T]]) -> T:
    """Run a coroutine that needs a database session from sync Celery code."""

    async def runner() -> T:
        session_factory = get_session_factory()
        async with session_factory() as session:
            try:
                result = await factory(session)
                await session.commit()
            except Exception:
                await session.rollback()
                raise
        return result

    return asyncio.run(runner())


async def _ingest_source(session: AsyncSession, source: str, query: str) -> int:
    service = EvidenceService(session, get_provider_registry())
    request = EvidenceSearchRequest(
        query=query, sources=[source], page=1, page_size=20, filters=SearchFilters()
    )
    response, _ = await service.search(request, ingest=True)
    return len(response.results)


@celery_app.task(name="medvanta.ingest_pubmed")
def ingest_pubmed(query: str) -> int:
    return run_async(lambda session: _ingest_source(session, "pubmed", query))


@celery_app.task(name="medvanta.ingest_pmc")
def ingest_pmc(query: str) -> int:
    return run_async(lambda session: _ingest_source(session, "pmc", query))


@celery_app.task(name="medvanta.ingest_europepmc")
def ingest_europepmc(query: str) -> int:
    return run_async(lambda session: _ingest_source(session, "europepmc", query))


@celery_app.task(name="medvanta.ingest_bookshelf")
def ingest_bookshelf(query: str) -> int:
    return run_async(lambda session: _ingest_source(session, "bookshelf", query))


async def _process_document(session: AsyncSession, document_id: uuid.UUID) -> int:
    """Re-run parsing, chunking, entities, claims and embeddings for a document."""
    service = EvidenceService(session, get_provider_registry())
    document = await service.get_document(document_id)
    provider = get_provider_registry().get(document.provider)
    if provider is None:
        return 0
    payload = await provider.get_document(document.external_id)
    if payload is None:
        return 0
    result = await service.ingest_document(payload)
    return result.chunks


@celery_app.task(name="medvanta.process_document")
def process_document(document_id: str) -> int:
    return run_async(lambda session: _process_document(session, uuid.UUID(document_id)))


async def _extract_entities(session: AsyncSession, document_id: uuid.UUID) -> int:
    pipeline = DocumentIngestionPipeline(session)
    chunks = await pipeline.documents.chunks_for_document(document_id)
    return await pipeline.extract_entities(chunks)


@celery_app.task(name="medvanta.extract_entities")
def extract_entities(document_id: str) -> int:
    return run_async(lambda session: _extract_entities(session, uuid.UUID(document_id)))


async def _generate_embeddings(session: AsyncSession, document_id: uuid.UUID) -> int:
    pipeline = DocumentIngestionPipeline(session)
    chunks = await pipeline.documents.chunks_for_document(document_id)
    return await pipeline.generate_embeddings(chunks)


@celery_app.task(name="medvanta.generate_embeddings")
def generate_embeddings(document_id: str) -> int:
    return run_async(
        lambda session: _generate_embeddings(session, uuid.UUID(document_id))
    )


async def _rebuild_index(session: AsyncSession) -> int:
    """Regenerate embeddings for chunks missing a vector for the active model."""
    provider = get_embedding_provider()
    indexed = select(EmbeddingRecord.chunk_id).where(
        EmbeddingRecord.model == provider.model
    )
    chunks = list(
        (
            await session.execute(
                select(DocumentChunk).where(DocumentChunk.id.not_in(indexed))
            )
        )
        .scalars()
        .all()
    )
    pipeline = DocumentIngestionPipeline(session)
    created = 0
    for start in range(0, len(chunks), INDEX_BATCH_SIZE):
        created += await pipeline.generate_embeddings(
            chunks[start : start + INDEX_BATCH_SIZE]
        )
    log_event(logger, "index.rebuilt", model=provider.model, chunks=created)
    return created


@celery_app.task(name="medvanta.rebuild_index")
def rebuild_index() -> int:
    return run_async(_rebuild_index)


async def _detect_conflicts(session: AsyncSession) -> int:
    claims = list((await session.execute(select(MedicalClaim))).scalars().all())
    conflicts = await detect_conflicts(session, claims)
    return len(conflicts)


@celery_app.task(name="medvanta.detect_conflicts")
def detect_conflicts_task() -> int:
    return run_async(_detect_conflicts)


async def _update_evidence_scores(session: AsyncSession) -> int:
    pipeline = DocumentIngestionPipeline(session)
    claims = list((await session.execute(select(MedicalClaim))).scalars().all())
    await pipeline.rescore_claims(claims)
    return len(claims)


@celery_app.task(name="medvanta.update_evidence_scores")
def update_evidence_scores() -> int:
    return run_async(_update_evidence_scores)


async def _sync_sources(session: AsyncSession) -> int:
    ingested = 0
    for name in get_provider_registry().enabled_names():
        for query in SYNC_QUERIES:
            ingested += await _ingest_source(session, name, query)
    return ingested


@celery_app.task(name="medvanta.sync_sources")
def sync_sources() -> int:
    return run_async(_sync_sources)


async def _verify_licenses(session: AsyncSession) -> int:
    """Re-evaluate stored license labels; never infer a missing license."""
    documents = list((await session.execute(select(Document))).scalars().all())
    changed = 0
    for document in documents:
        decision = evaluate_license(
            document.license, provider_reuse_flag=document.reuse_allowed
        )
        if decision.policy != document.ingestion_policy:
            document.ingestion_policy = decision.policy
            document.reuse_allowed = decision.reuse_allowed
            changed += 1
    return changed


@celery_app.task(name="medvanta.verify_licenses")
def verify_licenses() -> int:
    return run_async(_verify_licenses)


async def _detect_stale_evidence(session: AsyncSession) -> int:
    """Flag validated claims whose every supporting document is stale."""
    threshold = datetime.now(UTC) - STALE_AFTER
    fresh_documents = select(Document.id).where(Document.retrieved_at >= threshold)
    claims = list(
        (
            await session.execute(
                select(MedicalClaim).where(
                    MedicalClaim.status == ClaimStatus.VALIDATED,
                    ~select(ClaimEvidence.id)
                    .where(
                        ClaimEvidence.claim_id == MedicalClaim.id,
                        ClaimEvidence.document_id.in_(fresh_documents),
                    )
                    .exists(),
                )
            )
        )
        .scalars()
        .all()
    )
    for claim in claims:
        claim.status = ClaimStatus.OUTDATED
    log_event(logger, "stale_evidence_detected", claims=len(claims))
    return len(claims)


@celery_app.task(name="medvanta.detect_stale_evidence")
def detect_stale_evidence() -> int:
    return run_async(_detect_stale_evidence)


@celery_app.task(name="medvanta.retry_failed_ingestions")
def retry_failed_ingestions() -> int:
    """Re-ingest documents that were stored without any chunk."""

    async def runner(session: AsyncSession) -> int:
        documents = list((await session.execute(select(Document))).scalars().all())
        retried = 0
        pipeline = DocumentIngestionPipeline(session)
        for document in documents:
            chunks = await pipeline.documents.chunks_for_document(document.id)
            if chunks:
                continue
            retried += await _process_document(session, document.id)
        return retried

    return run_async(runner)
