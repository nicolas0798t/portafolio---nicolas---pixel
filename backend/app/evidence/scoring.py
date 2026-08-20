"""Evidence strength scoring.

The score is computed from source characteristics, never from an LLM
confidence value. The full explanation is persisted with the score.
"""

from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from app.models.enums import DocumentType, EvidenceStrength, SourceCategory

SOURCE_QUALITY: dict[SourceCategory, float] = {
    SourceCategory.CLINICAL_GUIDELINE: 1.0,
    SourceCategory.SCIENTIFIC_PUBLICATION: 0.8,
    SourceCategory.MEDICAL_TEXTBOOK: 0.7,
    SourceCategory.PUBLIC_HEALTH_DOCUMENT: 0.75,
}

PUBLICATION_TYPE_WEIGHT: dict[DocumentType, float] = {
    DocumentType.SYSTEMATIC_REVIEW: 1.0,
    DocumentType.META_ANALYSIS: 1.0,
    DocumentType.GUIDELINE: 0.95,
    DocumentType.RANDOMIZED_CONTROLLED_TRIAL: 0.85,
    DocumentType.REVIEW: 0.7,
    DocumentType.OBSERVATIONAL_STUDY: 0.6,
    DocumentType.BOOK_CHAPTER: 0.55,
    DocumentType.PUBLIC_HEALTH_DOCUMENT: 0.6,
    DocumentType.JOURNAL_ARTICLE: 0.5,
    DocumentType.CASE_REPORT: 0.3,
    DocumentType.PREPRINT: 0.25,
    DocumentType.OTHER: 0.2,
}

WEIGHTS = {
    "source_quality": 0.15,
    "publication_type": 0.20,
    "recency": 0.10,
    "number_of_sources": 0.15,
    "independent_sources": 0.10,
    "guideline_support": 0.08,
    "systematic_review_support": 0.07,
    "physician_validation": 0.10,
    "contradictory_evidence": 0.05,
}

THRESHOLDS = (
    (0.80, EvidenceStrength.VERY_HIGH),
    (0.65, EvidenceStrength.HIGH),
    (0.45, EvidenceStrength.MODERATE),
    (0.25, EvidenceStrength.LOW),
)


@dataclass
class EvidenceSourceInput:
    provider: str
    document_type: DocumentType
    source_category: SourceCategory
    publication_date: date | None
    supports: bool


@dataclass
class ScoreResult:
    score: float
    strength: EvidenceStrength
    explanation: dict[str, object] = field(default_factory=dict)


def recency_score(publication_date: date | None, *, today: date | None = None) -> float:
    if publication_date is None:
        return 0.3
    today = today or datetime.now(UTC).date()
    years = max((today - publication_date).days / 365.25, 0.0)
    if years <= 2:
        return 1.0
    if years >= 15:
        return 0.1
    return round(max(0.1, 1.0 - (years - 2) / 13 * 0.9), 3)


def score_evidence(
    sources: list[EvidenceSourceInput],
    *,
    physician_validated: bool = False,
    today: date | None = None,
) -> ScoreResult:
    if not sources:
        return ScoreResult(
            score=0.0,
            strength=EvidenceStrength.VERY_LOW,
            explanation={"reason": "No evidence sources attached to this claim."},
        )

    supporting = [source for source in sources if source.supports]
    contradicting = [source for source in sources if not source.supports]
    reference = supporting or sources

    source_quality = sum(
        SOURCE_QUALITY.get(source.source_category, 0.5) for source in reference
    ) / len(reference)
    publication_type = sum(
        PUBLICATION_TYPE_WEIGHT.get(source.document_type, 0.2) for source in reference
    ) / len(reference)
    recency = sum(
        recency_score(source.publication_date, today=today) for source in reference
    ) / len(reference)
    number_of_sources = min(len(supporting) / 5.0, 1.0)
    independent_providers = {source.provider for source in supporting}
    independent_sources = min(len(independent_providers) / 3.0, 1.0)
    guideline_support = (
        1.0
        if any(
            source.document_type == DocumentType.GUIDELINE
            or source.source_category == SourceCategory.CLINICAL_GUIDELINE
            for source in supporting
        )
        else 0.0
    )
    systematic_review_support = (
        1.0
        if any(
            source.document_type
            in {DocumentType.SYSTEMATIC_REVIEW, DocumentType.META_ANALYSIS}
            for source in supporting
        )
        else 0.0
    )
    physician_validation = 1.0 if physician_validated else 0.0
    contradiction_penalty = (
        0.0 if not supporting else min(len(contradicting) / max(len(supporting), 1), 1.0)
    )
    contradictory_component = 1.0 - contradiction_penalty

    components = {
        "source_quality": round(source_quality, 3),
        "publication_type": round(publication_type, 3),
        "recency": round(recency, 3),
        "number_of_sources": round(number_of_sources, 3),
        "independent_sources": round(independent_sources, 3),
        "guideline_support": guideline_support,
        "systematic_review_support": systematic_review_support,
        "physician_validation": physician_validation,
        "contradictory_evidence": round(contradictory_component, 3),
    }
    score = sum(WEIGHTS[key] * value for key, value in components.items())
    if not supporting:
        score = 0.0

    strength = EvidenceStrength.VERY_LOW
    for threshold, candidate in THRESHOLDS:
        if score >= threshold:
            strength = candidate
            break

    explanation = {
        "components": components,
        "weights": WEIGHTS,
        "supporting_sources": len(supporting),
        "contradicting_sources": len(contradicting),
        "independent_providers": sorted(independent_providers),
        "note": (
            "Score reflects the strength of the retrieved evidence, "
            "not a clinical probability."
        ),
    }
    return ScoreResult(score=round(score, 4), strength=strength, explanation=explanation)
