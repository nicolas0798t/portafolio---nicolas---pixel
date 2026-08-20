import uuid
from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import GUID, JSONBType
from app.models.enums import DocumentType, IngestionPolicy, SourceCategory


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Canonical, provider-agnostic representation of an evidence document."""

    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("provider", "external_id", name="provider_external_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    provider: Mapped[str] = mapped_column(String(64), index=True)
    external_id: Mapped[str] = mapped_column(String(160), index=True)
    title: Mapped[str] = mapped_column(Text)
    authors: Mapped[list] = mapped_column(JSONBType, default=list)
    publication_date: Mapped[date | None] = mapped_column(default=None)
    document_type: Mapped[DocumentType] = mapped_column(
        Enum(DocumentType, native_enum=False, length=48), default=DocumentType.OTHER
    )
    source_category: Mapped[SourceCategory] = mapped_column(
        Enum(SourceCategory, native_enum=False, length=48),
        default=SourceCategory.SCIENTIFIC_PUBLICATION,
    )
    abstract: Mapped[str | None] = mapped_column(Text, default=None)
    full_text_available: Mapped[bool] = mapped_column(Boolean, default=False)
    url: Mapped[str | None] = mapped_column(Text, default=None)
    doi: Mapped[str | None] = mapped_column(String(255), index=True, default=None)
    pmid: Mapped[str | None] = mapped_column(String(32), index=True, default=None)
    pmcid: Mapped[str | None] = mapped_column(String(32), index=True, default=None)
    book_id: Mapped[str | None] = mapped_column(String(64), default=None)
    publisher: Mapped[str | None] = mapped_column(String(255), default=None)
    journal: Mapped[str | None] = mapped_column(String(255), default=None)
    license: Mapped[str | None] = mapped_column(String(64), default=None)
    reuse_allowed: Mapped[bool] = mapped_column(Boolean, default=False)
    ingestion_policy: Mapped[IngestionPolicy] = mapped_column(
        Enum(IngestionPolicy, native_enum=False, length=32),
        default=IngestionPolicy.REFERENCE_ONLY,
    )
    language: Mapped[str] = mapped_column(String(16), default="en")
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    current_version: Mapped[int] = mapped_column(Integer, default=1)
    source_metadata: Mapped[dict] = mapped_column(JSONBType, default=dict)

    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document",
        order_by="DocumentVersion.version",
        cascade="all, delete-orphan",
    )


class DocumentVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version", name="document_version"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    content_hash: Mapped[str] = mapped_column(String(64), index=True)
    license: Mapped[str | None] = mapped_column(String(64), default=None)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    change_reason: Mapped[str] = mapped_column(String(64), default="INITIAL_INGESTION")
    raw_metadata: Mapped[dict] = mapped_column(JSONBType, default=dict)

    document: Mapped[Document] = relationship(back_populates="versions")
    sections: Mapped[list["DocumentSection"]] = relationship(
        back_populates="document_version", cascade="all, delete-orphan"
    )
    chunks: Mapped[list["DocumentChunk"]] = relationship(
        back_populates="document_version", cascade="all, delete-orphan"
    )


class DocumentSection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "document_sections"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    title: Mapped[str] = mapped_column(String(512))
    section_type: Mapped[str] = mapped_column(String(64), default="section")
    order_index: Mapped[int] = mapped_column(Integer, default=0)
    parent_title: Mapped[str | None] = mapped_column(String(512), default=None)

    document_version: Mapped[DocumentVersion] = relationship(back_populates="sections")


class DocumentChunk(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "document_chunks"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    document_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    document_version_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("document_versions.id", ondelete="CASCADE"), index=True
    )
    section: Mapped[str | None] = mapped_column(String(512), default=None)
    subsection: Mapped[str | None] = mapped_column(String(512), default=None)
    paragraph_index: Mapped[int] = mapped_column(Integer, default=0)
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    content_type: Mapped[str] = mapped_column(String(32), default="paragraph")
    text: Mapped[str] = mapped_column(Text)
    token_count: Mapped[int] = mapped_column(Integer, default=0)

    document_version: Mapped[DocumentVersion] = relationship(back_populates="chunks")
