import uuid
from datetime import date, datetime
from datetime import date as DateType
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    DocumentType,
    EvidenceStrength,
    IngestionPolicy,
    SourceCategory,
)


class EvidenceDocument(BaseModel):
    """Common normalized model every external provider must produce."""

    id: uuid.UUID | None = None
    provider: str
    external_id: str
    title: str
    authors: list[str] = Field(default_factory=list)
    publication_date: date | None = None
    document_type: DocumentType = DocumentType.OTHER
    source_category: SourceCategory = SourceCategory.SCIENTIFIC_PUBLICATION
    abstract: str | None = None
    full_text_available: bool = False
    url: str | None = None
    doi: str | None = None
    pmid: str | None = None
    pmcid: str | None = None
    book_id: str | None = None
    publisher: str | None = None
    journal: str | None = None
    license: str | None = None
    reuse_allowed: bool = False
    language: str = "en"
    retrieved_at: datetime
    content_hash: str = ""
    source_metadata: dict[str, Any] = Field(default_factory=dict)


class DocumentSectionPayload(BaseModel):
    title: str
    section_type: str = "section"
    order_index: int = 0
    parent_title: str | None = None
    paragraphs: list[str] = Field(default_factory=list)


class FullTextPayload(BaseModel):
    """Raw full text returned by a provider, already split into sections."""

    provider: str
    external_id: str
    license: str | None = None
    reuse_allowed: bool = False
    sections: list[DocumentSectionPayload] = Field(default_factory=list)
    retrieved_at: datetime

    @property
    def plain_text(self) -> str:
        parts: list[str] = []
        for section in self.sections:
            parts.append(section.title)
            parts.extend(section.paragraphs)
        return "\n".join(parts)


class SearchFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date_from: date | None = None
    date_to: date | None = None
    document_types: list[DocumentType] = Field(default_factory=list)
    language: str | None = None
    full_text_only: bool = False
    limit: int = Field(default=20, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class EvidenceSearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, max_length=512)
    sources: list[str] = Field(default_factory=lambda: ["pubmed"])
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    filters: SearchFilters = Field(default_factory=SearchFilters)


class SearchResultItem(BaseModel):
    id: uuid.UUID | None = None
    title: str
    source: str
    identifier: str
    document_type: DocumentType
    publication_date: date | None = None
    relevance_score: float = 0.0
    evidence_strength: EvidenceStrength = EvidenceStrength.VERY_LOW
    full_text_available: bool = False
    url: str | None = None
    license: str | None = None
    reuse_allowed: bool = False


class EvidenceSearchResponse(BaseModel):
    query: str
    normalized_query: dict[str, Any] = Field(default_factory=dict)
    results: list[SearchResultItem] = Field(default_factory=list)
    sources_queried: list[str] = Field(default_factory=list)
    sources_unavailable: list[str] = Field(default_factory=list)


class SourceProvenance(BaseModel):
    source: str
    source_id: str
    document: str
    section: str | None = None
    publication: str | None = None
    date: DateType | None = None
    license: str | None = None
    excerpt: str
    retrieved_at: datetime
    url: str | None = None


class EvidenceDocumentDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    provider: str
    external_id: str
    title: str
    authors: list[str]
    publication_date: date | None
    document_type: DocumentType
    source_category: SourceCategory
    abstract: str | None
    full_text_available: bool
    url: str | None
    doi: str | None
    pmid: str | None
    pmcid: str | None
    license: str | None
    reuse_allowed: bool
    ingestion_policy: IngestionPolicy
    language: str
    retrieved_at: datetime
    content_hash: str
    current_version: int


class Citation(BaseModel):
    index: int
    source_name: str
    document_title: str
    identifier: str
    section: str | None = None
    url: str | None = None
    publication_date: date | None = None
    excerpt: str | None = None
    document_id: uuid.UUID | None = None
    chunk_id: uuid.UUID | None = None
