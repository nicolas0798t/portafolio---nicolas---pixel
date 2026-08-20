"""Versioned report generation with a reproducible evidence snapshot."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import InsufficientEvidenceError, NotFoundError
from app.models.report import Report, ReportSection
from app.models.user import User
from app.providers.registry import ProviderRegistry
from app.schemas.clinical import ClinicalAnalyzeRequest, DifferentialRequest
from app.schemas.report import ReportRequest
from app.services.clinical_service import ClinicalService

SECTION_ORDER = (
    "clinical_question",
    "extracted_findings",
    "relevant_concepts",
    "differential",
    "supporting_evidence",
    "conflicting_evidence",
    "evidence_strength",
    "limitations",
    "sources",
    "physician_review",
)

LIMITATIONS = (
    "This report is generated in a research / development environment. It is "
    "clinical decision support derived from retrieved literature, not a "
    "diagnosis, and requires assessment by a qualified healthcare professional."
)


class ReportService:
    def __init__(self, session: AsyncSession, registry: ProviderRegistry) -> None:
        self.session = session
        self.clinical = ClinicalService(session, registry)

    async def _next_version(self, report_key: uuid.UUID) -> int:
        current = (
            await self.session.execute(
                select(func.max(Report.version)).where(Report.report_key == report_key)
            )
        ).scalar()
        return int(current or 0) + 1

    async def generate(self, request: ReportRequest, user: User | None) -> Report:
        analysis = await self.clinical.analyze(
            ClinicalAnalyzeRequest(
                query=request.clinical_question, sources=request.sources
            )
        )
        try:
            differential = await self.clinical.differential(
                DifferentialRequest(
                    findings=request.findings or analysis.findings,
                    query=request.clinical_question,
                )
            )
        except InsufficientEvidenceError:
            # Recorded as a limitation instead of failing the whole report.
            differential = None

        report_key = request.report_key or uuid.uuid4()
        report = Report(
            report_key=report_key,
            version=await self._next_version(report_key),
            title=request.title or f"Evidence report: {request.clinical_question}",
            clinical_question=request.clinical_question,
            created_by=user.id if user else None,
            evidence_snapshot={
                "query": analysis.query,
                "findings": analysis.findings,
                "citations": [
                    citation.model_dump(mode="json") for citation in analysis.citations
                ],
                "claims": [claim.model_dump(mode="json") for claim in analysis.claims],
                "conflicts": [
                    conflict.model_dump(mode="json") for conflict in analysis.conflicts
                ],
                "differential": (
                    differential.model_dump(mode="json") if differential else None
                ),
            },
            generation_metadata=analysis.generation,
        )
        self.session.add(report)
        await self.session.flush()

        sections = {
            "clinical_question": (request.clinical_question, {}),
            "extracted_findings": ("", {"findings": analysis.findings}),
            "relevant_concepts": ("", {"concepts": analysis.findings}),
            "differential": (
                "",
                {
                    "differential": (
                        differential.model_dump(mode="json")["differential"]
                        if differential
                        else []
                    )
                },
            ),
            "supporting_evidence": (analysis.summary, {}),
            "conflicting_evidence": (
                "",
                {
                    "conflicts": [
                        conflict.model_dump(mode="json")
                        for conflict in analysis.conflicts
                    ]
                },
            ),
            "evidence_strength": (
                "",
                {
                    "claims": [
                        {
                            "claim": claim.claim_text,
                            "strength": claim.evidence_strength.value,
                            "score": claim.evidence_score,
                            "explanation": claim.score_explanation,
                        }
                        for claim in analysis.claims
                    ]
                },
            ),
            "limitations": (LIMITATIONS, {"warnings": analysis.warnings}),
            "sources": (
                "",
                {
                    "citations": [
                        citation.model_dump(mode="json")
                        for citation in analysis.citations
                    ]
                },
            ),
            "physician_review": (
                "Pending review by a verified physician.",
                {"status": "PENDING_REVIEW"},
            ),
        }

        for index, key in enumerate(SECTION_ORDER):
            body, payload = sections[key]
            self.session.add(
                ReportSection(
                    report_id=report.id,
                    key=key,
                    title=key.replace("_", " ").title(),
                    order_index=index,
                    body=body,
                    payload=payload,
                )
            )
        await self.session.flush()
        await self.session.refresh(report)
        return report

    async def get(self, report_id: uuid.UUID) -> Report:
        report = await self.session.get(Report, report_id)
        if report is None:
            raise NotFoundError("Report not found", details={"report_id": str(report_id)})
        return report
