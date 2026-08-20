import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.document import (
    Document,
    DocumentChunk,
    DocumentSection,
    DocumentVersion,
)


class DocumentRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, document_id: uuid.UUID) -> Document | None:
        return await self.session.get(Document, document_id)

    async def get_by_external(self, provider: str, external_id: str) -> Document | None:
        result = await self.session.execute(
            select(Document).where(
                Document.provider == provider, Document.external_id == external_id
            )
        )
        return result.scalar_one_or_none()

    async def add(self, document: Document) -> Document:
        self.session.add(document)
        await self.session.flush()
        return document

    async def add_version(self, version: DocumentVersion) -> DocumentVersion:
        self.session.add(version)
        await self.session.flush()
        return version

    async def latest_version(self, document_id: uuid.UUID) -> DocumentVersion | None:
        result = await self.session.execute(
            select(DocumentVersion)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.version.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def replace_sections(
        self, version_id: uuid.UUID, sections: list[DocumentSection]
    ) -> None:
        await self.session.execute(
            delete(DocumentSection).where(
                DocumentSection.document_version_id == version_id
            )
        )
        self.session.add_all(sections)
        await self.session.flush()

    async def replace_chunks(
        self, version_id: uuid.UUID, chunks: list[DocumentChunk]
    ) -> None:
        await self.session.execute(
            delete(DocumentChunk).where(DocumentChunk.document_version_id == version_id)
        )
        self.session.add_all(chunks)
        await self.session.flush()

    async def chunks_for_version(self, version_id: uuid.UUID) -> list[DocumentChunk]:
        result = await self.session.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_version_id == version_id)
            .order_by(DocumentChunk.chunk_index)
        )
        return list(result.scalars().all())

    async def chunks_for_document(self, document_id: uuid.UUID) -> list[DocumentChunk]:
        result = await self.session.execute(
            select(DocumentChunk)
            .where(DocumentChunk.document_id == document_id)
            .order_by(DocumentChunk.chunk_index)
        )
        return list(result.scalars().all())

    async def sections_for_document(
        self, document_id: uuid.UUID
    ) -> list[DocumentSection]:
        result = await self.session.execute(
            select(DocumentSection)
            .where(DocumentSection.document_id == document_id)
            .order_by(DocumentSection.order_index)
        )
        return list(result.scalars().all())

    async def count(self) -> int:
        result = await self.session.execute(select(Document.id))
        return len(result.scalars().all())
