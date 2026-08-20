import uuid
from datetime import datetime

from sqlalchemy import DateTime, Enum, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.db.types import GUID, JSONBType
from app.models.enums import (
    ClaimStatus,
    ClaimType,
    ConflictStatus,
    ConflictType,
    EvidenceRelationship,
    EvidenceStrength,
    ReviewDecision,
    ReviewStatus,
)


class MedicalClaim(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "evidence_claims"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    claim_text: Mapped[str] = mapped_column(Text)
    claim_type: Mapped[ClaimType] = mapped_column(
        Enum(ClaimType, native_enum=False, length=48), default=ClaimType.OTHER
    )
    status: Mapped[ClaimStatus] = mapped_column(
        Enum(ClaimStatus, native_enum=False, length=32), default=ClaimStatus.DRAFT
    )
    evidence_strength: Mapped[EvidenceStrength] = mapped_column(
        Enum(EvidenceStrength, native_enum=False, length=32),
        default=EvidenceStrength.VERY_LOW,
    )
    evidence_score: Mapped[float] = mapped_column(Float, default=0.0)
    score_explanation: Mapped[dict] = mapped_column(JSONBType, default=dict)
    subject_concept_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("clinical_concepts.id", ondelete="SET NULL"), default=None
    )
    object_concept_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("clinical_concepts.id", ondelete="SET NULL"), default=None
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="SET NULL"), default=None
    )

    evidence: Mapped[list["ClaimEvidence"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", lazy="selectin"
    )
    validation_events: Mapped[list["ValidationEvent"]] = relationship(
        back_populates="claim",
        cascade="all, delete-orphan",
        order_by="ValidationEvent.created_at",
    )


class ClaimEvidence(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Provenance link between a claim and the exact chunk supporting it."""

    __tablename__ = "claim_evidence"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("evidence_claims.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    chunk_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("document_chunks.id", ondelete="SET NULL"), default=None
    )
    relationship_type: Mapped[EvidenceRelationship] = mapped_column(
        "relationship",
        Enum(EvidenceRelationship, native_enum=False, length=32),
        default=EvidenceRelationship.SUPPORTS,
    )
    support_level: Mapped[float] = mapped_column(Float, default=0.0)
    excerpt: Mapped[str] = mapped_column(Text)

    claim: Mapped[MedicalClaim] = relationship(back_populates="evidence")


class EvidenceConflict(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "evidence_conflicts"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    claim_a: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("evidence_claims.id", ondelete="CASCADE"), index=True
    )
    claim_b: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("evidence_claims.id", ondelete="CASCADE"), default=None
    )
    source_a: Mapped[str] = mapped_column(String(255))
    source_b: Mapped[str] = mapped_column(String(255))
    conflict_type: Mapped[ConflictType] = mapped_column(
        Enum(ConflictType, native_enum=False, length=48),
        default=ConflictType.DIRECT_CONTRADICTION,
    )
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolution_status: Mapped[ConflictStatus] = mapped_column(
        Enum(ConflictStatus, native_enum=False, length=32), default=ConflictStatus.OPEN
    )
    resolution_note: Mapped[str | None] = mapped_column(Text, default=None)
    details: Mapped[dict] = mapped_column(JSONBType, default=dict)


class MedicalReview(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Review queue entry for physician validation of a claim."""

    __tablename__ = "medical_reviews"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("evidence_claims.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[ReviewStatus] = mapped_column(
        Enum(ReviewStatus, native_enum=False, length=32), default=ReviewStatus.QUEUED
    )
    assigned_to: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("users.id", ondelete="SET NULL"), default=None
    )
    priority: Mapped[int] = mapped_column(default=0)
    notes: Mapped[str | None] = mapped_column(Text, default=None)

    claim: Mapped[MedicalClaim] = relationship(lazy="selectin")


class ValidationEvent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Immutable history of validation decisions. Never deleted."""

    __tablename__ = "validation_events"

    id: Mapped[uuid.UUID] = mapped_column(GUID, primary_key=True, default=uuid.uuid4)
    claim_id: Mapped[uuid.UUID] = mapped_column(
        GUID, ForeignKey("evidence_claims.id", ondelete="CASCADE"), index=True
    )
    review_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("medical_reviews.id", ondelete="SET NULL"), default=None
    )
    physician_id: Mapped[uuid.UUID | None] = mapped_column(
        GUID, ForeignKey("physicians.id", ondelete="SET NULL"), default=None
    )
    decision: Mapped[ReviewDecision] = mapped_column(
        Enum(ReviewDecision, native_enum=False, length=32)
    )
    comment: Mapped[str | None] = mapped_column(Text, default=None)
    previous_status: Mapped[ClaimStatus] = mapped_column(
        Enum(ClaimStatus, native_enum=False, length=32)
    )
    new_status: Mapped[ClaimStatus] = mapped_column(
        Enum(ClaimStatus, native_enum=False, length=32)
    )

    claim: Mapped[MedicalClaim] = relationship(back_populates="validation_events")
