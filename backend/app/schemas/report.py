import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.clinical import ResponseSafetyMetadata


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    clinical_question: str = Field(min_length=2, max_length=1000)
    title: str | None = None
    findings: list[str] = Field(default_factory=list, max_length=25)
    sources: list[str] = Field(default_factory=lambda: ["pubmed", "pmc", "europepmc"])
    report_key: uuid.UUID | None = None


class ReportSectionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    key: str
    title: str
    order_index: int
    body: str
    payload: dict[str, Any] = Field(default_factory=dict)


class ReportOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    report_key: uuid.UUID
    version: int
    title: str
    clinical_question: str
    created_by: uuid.UUID | None = None
    created_at: datetime
    sections: list[ReportSectionOut] = Field(default_factory=list)
    evidence_snapshot: dict[str, Any] = Field(default_factory=dict)
    generation_metadata: dict[str, Any] = Field(default_factory=dict)
    safety: ResponseSafetyMetadata = Field(default_factory=ResponseSafetyMetadata)
