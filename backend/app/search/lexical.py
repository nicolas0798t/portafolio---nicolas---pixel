"""Lexical search over stored chunks (PostgreSQL full-text search)."""

import uuid
from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.document import DocumentChunk


@dataclass
class LexicalHit:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    text: str
    score: float


def _python_score(text: str, terms: list[str]) -> float:
    lowered = text.lower()
    matched = sum(1 for term in terms if term in lowered)
    if not terms:
        return 0.0
    return round(matched / len(terms), 4)


async def lexical_search(
    session: AsyncSession, query: str, terms: list[str], *, limit: int = 30
) -> list[LexicalHit]:
    search_terms = [term.lower() for term in (terms or query.split()) if term]
    if not search_terms:
        return []

    if not settings.is_sqlite:
        tsvector = func.to_tsvector("english", DocumentChunk.text)
        tsquery = func.plainto_tsquery("english", " ".join(search_terms))
        rank = func.ts_rank(tsvector, tsquery).label("rank")
        stmt = (
            select(DocumentChunk, rank)
            .where(tsvector.op("@@")(tsquery))
            .order_by(rank.desc())
            .limit(limit)
        )
        rows = (await session.execute(stmt)).all()
        if rows:
            return [
                LexicalHit(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    text=chunk.text,
                    score=float(score),
                )
                for chunk, score in rows
            ]

    conditions = [DocumentChunk.text.ilike(f"%{term}%") for term in search_terms]
    stmt = select(DocumentChunk).where(or_(*conditions)).limit(limit * 4)
    chunks = list((await session.execute(stmt)).scalars().all())
    hits = [
        LexicalHit(
            chunk_id=chunk.id,
            document_id=chunk.document_id,
            text=chunk.text,
            score=_python_score(chunk.text, search_terms),
        )
        for chunk in chunks
    ]
    hits.sort(key=lambda hit: hit.score, reverse=True)
    return hits[:limit]
