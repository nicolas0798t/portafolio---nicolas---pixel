"""Integration tests: ingestion pipeline, hybrid retrieval and background jobs."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ingestion.pipeline import DocumentIngestionPipeline
from app.models.claim import ClaimEvidence, MedicalClaim
from app.models.document import Document, DocumentChunk, DocumentVersion
from app.models.enums import IngestionPolicy
from app.models.search import EmbeddingRecord
from app.providers.evidence.mocks import MockPMCProvider
from app.schemas.evidence import SearchFilters
from app.search.hybrid import HybridRetriever
from app.search.query_normalizer import normalize_query
from app.search.semantic import semantic_search
from app.workers import tasks as worker_tasks
from app.workers.celery_app import celery_app


async def _ingest_fixtures(session: AsyncSession) -> DocumentIngestionPipeline:
    provider = MockPMCProvider()
    pipeline = DocumentIngestionPipeline(session)
    documents = await provider.search("fever headache rash", SearchFilters())
    assert documents
    for document in documents:
        full_text = await provider.get_full_text(document.external_id)
        await pipeline.ingest(document, full_text)
    await session.flush()
    return pipeline


async def test_pipeline_produces_chunks_claims_and_embeddings(
    session: AsyncSession,
) -> None:
    await _ingest_fixtures(session)

    chunks = (await session.execute(select(func.count(DocumentChunk.id)))).scalar_one()
    embeddings = (
        await session.execute(select(func.count(EmbeddingRecord.id)))
    ).scalar_one()
    claims = (await session.execute(select(MedicalClaim))).scalars().all()
    assert chunks > 0
    assert embeddings == chunks
    assert claims

    for claim in claims:
        evidence = (
            (
                await session.execute(
                    select(ClaimEvidence).where(ClaimEvidence.claim_id == claim.id)
                )
            )
            .scalars()
            .all()
        )
        assert evidence, "RULE 2: a claim always keeps its source"
        assert all(row.excerpt for row in evidence)
        assert claim.score_explanation


async def test_reingestion_is_deduplicated_and_versioned(
    session: AsyncSession,
) -> None:
    await _ingest_fixtures(session)
    documents_before = (
        await session.execute(select(func.count(Document.id)))
    ).scalar_one()
    versions_before = (
        await session.execute(select(func.count(DocumentVersion.id)))
    ).scalar_one()

    await _ingest_fixtures(session)

    assert (
        await session.execute(select(func.count(Document.id)))
    ).scalar_one() == documents_before
    assert (
        await session.execute(select(func.count(DocumentVersion.id)))
    ).scalar_one() == versions_before


async def test_license_policy_is_persisted_per_document(
    session: AsyncSession,
) -> None:
    await _ingest_fixtures(session)
    documents = (await session.execute(select(Document))).scalars().all()
    assert documents
    for document in documents:
        assert document.ingestion_policy in set(IngestionPolicy)
        if document.ingestion_policy != IngestionPolicy.STORE_FULL_TEXT:
            assert document.reuse_allowed is False


async def test_hybrid_and_semantic_search_return_ranked_chunks(
    session: AsyncSession,
) -> None:
    await _ingest_fixtures(session)

    semantic = await semantic_search(session, "fever and rash", limit=5)
    assert semantic
    assert all(0.0 <= hit.score <= 1.0 for hit in semantic)

    normalized = normalize_query("fever headache rash")
    hybrid = await HybridRetriever(session).retrieve(normalized, limit=5)
    assert hybrid
    scores = [chunk.score for chunk in hybrid]
    assert scores == sorted(scores, reverse=True)
    for chunk in hybrid:
        assert chunk.source
        assert chunk.identifier
        assert chunk.document_title


def test_background_jobs_and_schedules_are_registered() -> None:
    assert worker_tasks.ingest_pubmed.name == "medvanta.ingest_pubmed"
    expected_tasks = {
        "medvanta.ingest_pubmed",
        "medvanta.ingest_pmc",
        "medvanta.ingest_bookshelf",
        "medvanta.ingest_europepmc",
        "medvanta.process_document",
        "medvanta.extract_entities",
        "medvanta.generate_embeddings",
        "medvanta.rebuild_index",
        "medvanta.detect_conflicts",
        "medvanta.update_evidence_scores",
    }
    assert expected_tasks <= set(celery_app.tasks)

    scheduled = {entry["task"] for entry in celery_app.conf.beat_schedule.values()}
    assert "medvanta.sync_sources" in scheduled
    assert "medvanta.verify_licenses" in scheduled
    assert "medvanta.detect_stale_evidence" in scheduled
    assert "medvanta.retry_failed_ingestions" in scheduled
