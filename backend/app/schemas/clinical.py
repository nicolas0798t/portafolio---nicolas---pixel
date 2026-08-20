import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import (
    ClaimStatus,
    ClaimType,
    ConflictStatus,
    ConflictType,
    EvidenceStrength,
)
from app.schemas.evidence import Citation

PHYSICIAN_ASSESSMENT_WARNING = (
    "Requires assessment by a qualified healthcare professional."
)


class EvidenceChunkRef(BaseModel):
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    text: str
    section: str | None = None
    subsection: str | None = None
    source: str
    identifier: str
    document_title: str
    publication_date: date | None = None
    license: str | None = None
    url: str | None = None
    score: float = 0.0


class ClaimSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_text: str
    claim_type: ClaimType
    status: ClaimStatus
    evidence_strength: EvidenceStrength
    evidence_score: float
    score_explanation: dict[str, Any] = Field(default_factory=dict)
    supporting_sources: int = 0
    contradicting_sources: int = 0


class ConflictSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    claim_a: uuid.UUID
    claim_b: uuid.UUID | None = None
    source_a: str
    source_b: str
    conflict_type: ConflictType
    detected_at: datetime
    resolution_status: ConflictStatus
    details: dict[str, Any] = Field(default_factory=dict)


class EvidencePack(BaseModel):
    """The only medical context an LLM is allowed to receive."""

    query: str
    clinical_concepts: list[str] = Field(default_factory=list)
    retrieved_chunks: list[EvidenceChunkRef] = Field(default_factory=list)
    source_metadata: list[dict[str, Any]] = Field(default_factory=list)
    claims: list[ClaimSummary] = Field(default_factory=list)
    conflicts: list[ConflictSummary] = Field(default_factory=list)
    evidence_scores: dict[str, Any] = Field(default_factory=dict)
    generated_at: datetime


class ClinicalAnalyzeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, max_length=1000)
    sources: list[str] = Field(default_factory=lambda: ["pubmed", "pmc", "europepmc"])
    max_chunks: int = Field(default=20, ge=1, le=100)


class DifferentialRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    findings: list[str] = Field(default_factory=list, max_length=25)
    query: str | None = None
    max_conditions: int = Field(default=10, ge=1, le=50)


class DifferentialItem(BaseModel):
    condition: str
    condition_concept_id: uuid.UUID | None = None
    evidence_strength: EvidenceStrength
    evidence_match_score: float
    matching_findings: list[str] = Field(default_factory=list)
    missing_findings: list[str] = Field(default_factory=list)
    supporting_sources: int = 0
    contradicting_sources: int = 0
    conflicting_sources: int = 0
    citations: list[Citation] = Field(default_factory=list)


class ResponseSafetyMetadata(BaseModel):
    response_type: Literal["CLINICAL_DECISION_SUPPORT"] = "CLINICAL_DECISION_SUPPORT"
    diagnosis_confirmed: Literal[False] = False
    requires_physician_assessment: Literal[True] = True
    environment: str = "Research / Development Environment"


class DifferentialResponse(BaseModel):
    query: str
    findings: list[str] = Field(default_factory=list)
    differential: list[DifferentialItem] = Field(default_factory=list)
    conflicts: list[ConflictSummary] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    safety: ResponseSafetyMetadata = Field(default_factory=ResponseSafetyMetadata)


class ClinicalAnalysisResponse(BaseModel):
    query: str
    findings: list[str] = Field(default_factory=list)
    summary: str
    grounded: bool
    claims: list[ClaimSummary] = Field(default_factory=list)
    conflicts: list[ConflictSummary] = Field(default_factory=list)
    citations: list[Citation] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    generation: dict[str, Any] = Field(default_factory=dict)
    safety: ResponseSafetyMetadata = Field(default_factory=ResponseSafetyMetadata)


class ComparisonRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conditions: list[str] = Field(min_length=2, max_length=6)
    findings: list[str] = Field(default_factory=list, max_length=25)


class ComparisonFindingRow(BaseModel):
    finding: str
    conditions: dict[str, str]
    evidence: dict[str, list[Citation]] = Field(default_factory=dict)


class ComparisonResponse(BaseModel):
    conditions: list[str]
    findings: list[ComparisonFindingRow] = Field(default_factory=list)
    conflicts: list[ConflictSummary] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    safety: ResponseSafetyMetadata = Field(default_factory=ResponseSafetyMetadata)


class GroundingResult(BaseModel):
    grounded: bool
    unsupported_claims: list[str] = Field(default_factory=list)
    supported_sentences: list[str] = Field(default_factory=list)
