import uuid

from sqlalchemy import Enum, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import GUID, JSONBType
from app.models.enums import (
    ClaimStatus,
    EntityType,
    EvidenceStrength,
    RelationType,
)


class ClinicalConcept(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Normalized clinical concept (canonical term for a set of synonyms)."""

    __tablename__ = "clinical_concepts"
    __table_args__ = (
        UniqueConstraint("canonical_name", "entity_type", name="canonical_entity"),
    )

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    canonical_name: Mapped[str] = mapped_column(String(255), index=True)
    entity_type: Mapped[EntityType] = mapped_column(
        Enum(EntityType, native_enum=False, length=48)
    )
    description: Mapped[str | None] = mapped_column(Text, default=None)
    external_codes: Mapped[dict] = mapped_column(JSONBType, default=dict)

    synonyms: Mapped[list["ClinicalConceptSynonym"]] = relationship(
        back_populates="concept", cascade="all, delete-orphan", lazy="selectin"
    )


class ClinicalConceptSynonym(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "clinical_concept_synonyms"
    __table_args__ = (UniqueConstraint("concept_id", "term", name="concept_term"),)

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    concept_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("clinical_concepts.id", ondelete="CASCADE"), index=True
    )
    term: Mapped[str] = mapped_column(String(255), index=True)
    source: Mapped[str] = mapped_column(String(64), default="curated")

    concept: Mapped[ClinicalConcept] = relationship(back_populates="synonyms")


class ConceptRelation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Knowledge graph edge. Never created without provenance (claim_id)."""

    __tablename__ = "concept_relations"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    subject_concept_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("clinical_concepts.id", ondelete="CASCADE"), index=True
    )
    object_concept_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("clinical_concepts.id", ondelete="CASCADE"), index=True
    )
    relation_type: Mapped[RelationType] = mapped_column(
        Enum(RelationType, native_enum=False, length=48)
    )
    claim_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("evidence_claims.id", ondelete="CASCADE"), index=True
    )
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    validation_status: Mapped[ClaimStatus] = mapped_column(
        Enum(ClaimStatus, native_enum=False, length=32), default=ClaimStatus.DRAFT
    )
    evidence_strength: Mapped[EvidenceStrength] = mapped_column(
        Enum(EvidenceStrength, native_enum=False, length=32),
        default=EvidenceStrength.VERY_LOW,
    )
    supporting_documents: Mapped[int] = mapped_column(Integer, default=0)
    contradicting_documents: Mapped[int] = mapped_column(Integer, default=0)

    subject: Mapped[ClinicalConcept] = relationship(
        foreign_keys=[subject_concept_id], lazy="selectin"
    )
    object: Mapped[ClinicalConcept] = relationship(
        foreign_keys=[object_concept_id], lazy="selectin"
    )


class ChunkEntity(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Medical entity mention extracted from a chunk, with character offsets."""

    __tablename__ = "chunk_entities"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    chunk_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("document_chunks.id", ondelete="CASCADE"), index=True
    )
    concept_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("clinical_concepts.id", ondelete="SET NULL"), default=None
    )
    entity: Mapped[str] = mapped_column(String(255), index=True)
    entity_type: Mapped[EntityType] = mapped_column(
        Enum(EntityType, native_enum=False, length=48)
    )
    start_offset: Mapped[int] = mapped_column(Integer, default=0)
    end_offset: Mapped[int] = mapped_column(Integer, default=0)
    extractor: Mapped[str] = mapped_column(String(64), default="rule-based-v1")
