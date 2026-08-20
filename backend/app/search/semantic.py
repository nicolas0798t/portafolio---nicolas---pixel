"""Semantic search over chunk embeddings (pgvector, with a portable fallback)."""

import math
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.document import DocumentChunk
from app.models.search import EmbeddingRecord
from app.providers.embedding import get_embedding_provider


@dataclass
class SemanticHit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    text: str
    score: float


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    norm_left = math.sqrt(sum(a * a for a in left))
    norm_right = math.sqrt(sum(b * b for b in right))
    if norm_left == 0 or norm_right == 0:
        return 0.0
    return dot / (norm_left * norm_right)


async def semantic_search(
    session: AsyncSession, query: str, *, limit: int = 30
) -> list[SemanticHit]:
    provider = get_embedding_provider()
    vector = await provider.embed_text(query)

    base = select(EmbeddingRecord, DocumentChunk).join(
        DocumentChunk, DocumentChunk.id == EmbeddingRecord.chunk_id
    )
    # Embeddings from incompatible models are never mixed.
    base = base.where(EmbeddingRecord.model == provider.model)

    if not settings.is_sqlite:
        try:
            distance = EmbeddingRecord.embedding.cosine_distance(vector)
            rows = (
                await session.execute(base.order_by(distance.asc()).limit(limit))
            ).all()
            return [
                SemanticHit(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    text=chunk.text,
                    score=round(cosine_similarity(list(record.embedding), vector), 4),
                )
                for record, chunk in rows
            ]
        except AttributeError:  # pragma: no cover - pgvector not installed
            pass

    rows = (await session.execute(base)).all()
    hits = [
        SemanticHit(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            text=chunk.text,
            score=round(cosine_similarity(list(record.embedding), vector), 4),
        )
        for record, chunk in rows
    ]
    hits.sort(key=lambda hit: hit.score, reverse=True)
    return hits[:limit]
