import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    ClaimStatus,
    ClaimType,
    EvidenceRelationship,
    EvidenceStrength,
    ReviewDecision,
    ReviewStatus,
)
from app.schemas.evidence import Citation


class ClaimEvidenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    chunk_id: uuid.UUID | None = None
    relationship_type: EvidenceRelationship
    support_level: float
    excerpt: str


class ClaimOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_text: str
    claim_type: ClaimType
    status: ClaimStatus
    evidence_strength: EvidenceStrength
    evidence_score: float
    score_explanation: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class ClaimDetail(ClaimOut):
    evidence: list[ClaimEvidenceOut] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    conflicts: list[uuid.UUID] = Field(default_factory=list)


class ReviewDecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: ReviewDecision
    comment: str | None = Field(default=None, max_length=2000)


class ReviewCommentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comment: str | None = Field(default=None, max_length=2000)


class ReviewOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_id: uuid.UUID
    status: ReviewStatus
    assigned_to: uuid.UUID | None = None
    priority: int
    notes: str | None = None
    created_at: datetime


class ValidationEventOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_id: uuid.UUID
    review_id: uuid.UUID | None = None
    physician_id: uuid.UUID | None = None
    decision: ReviewDecision
    comment: str | None = None
    previous_status: ClaimStatus
    new_status: ClaimStatus
    created_at: datetime
