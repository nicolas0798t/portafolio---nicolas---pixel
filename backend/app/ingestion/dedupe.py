"""Cross-provider duplicate detection.

Priority: DOI > PMID > PMCID > provider/external_id > content_hash.
"""

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import Document
from app.schemas.evidence import EvidenceDocument

IDENTIFIER_PRIORITY = ("doi", "pmid", "pmcid")


async def find_existing_document(
    session: AsyncSession, candidate: EvidenceDocument
) -> Document | None:
    for field in IDENTIFIER_PRIORITY:
        value = getattr(candidate, field)
        if not value:
            continue
        result = await session.execute(
            select(Document).where(getattr(Document, field) == value).limit(1)
        )
        document = result.scalar_one_or_none()
        if document is not None:
            return document

    result = await session.execute(
        select(Document)
        .where(
            or_(
                (Document.provider == candidate.provider)
                & (Document.external_id == candidate.external_id),
                Document.content_hash == candidate.content_hash,
            )
        )
        .limit(1)
    )
    return result.scalar_one_or_none()
