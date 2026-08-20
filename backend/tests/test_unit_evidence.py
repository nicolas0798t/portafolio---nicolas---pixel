"""Unit tests: normalization, parsing, chunking, scoring, licensing, grounding."""

from datetime import UTC, date, datetime

import pytest

from app.core.exceptions import InvalidQueryError
from app.evidence.grounding import GroundingValidator
from app.evidence.scoring import EvidenceSourceInput, recency_score, score_evidence
from app.ingestion.chunking import chunk_sections
from app.ingestion.hashing import content_hash
from app.ingestion.license_policy import evaluate_license
from app.models.enums import (
    DocumentType,
    EvidenceStrength,
    IngestionPolicy,
    SourceCategory,
)
from app.schemas.clinical import EvidencePack
from app.schemas.evidence import Citation, DocumentSectionPayload
from app.search.query_normalizer import normalize_query


def test_query_normalization_extracts_findings_without_diagnosing() -> None:
    normalized = normalize_query("patient has fever, headache and rash")
    assert normalized.clinical_findings == ["fever", "headache", "rash"]
    assert all(concept.matched for concept in normalized.concepts)


def test_query_normalization_rejects_empty_query() -> None:
    with pytest.raises(InvalidQueryError):
        normalize_query("   ")


def test_chunking_preserves_section_structure() -> None:
    sections = [
        DocumentSectionPayload(
            title="Clinical features",
            section_type="SECTION",
            order_index=0,
            paragraphs=["Fever is common.", "Rash appears later."],
        )
    ]
    chunks = chunk_sections(sections)
    assert chunks
    assert {chunk.section for chunk in chunks} == {"Clinical features"}
    assert all(chunk.token_count > 0 for chunk in chunks)
    assert [chunk.chunk_index for chunk in chunks] == list(range(len(chunks)))


def test_content_hash_is_stable_and_sensitive() -> None:
    first = content_hash("Title", "Abstract", "Body", "10.1000/demo")
    assert first == content_hash("Title", "Abstract", "Body", "10.1000/demo")
    assert first != content_hash("Title", "Abstract", "Body changed", "10.1000/demo")


def test_missing_license_never_allows_full_text_storage() -> None:
    decision = evaluate_license(None)
    assert decision.reuse_allowed is False
    assert decision.policy == IngestionPolicy.STORE_METADATA_ONLY


def test_unknown_license_is_reference_only() -> None:
    decision = evaluate_license("Custom publisher terms")
    assert decision.policy == IngestionPolicy.REFERENCE_ONLY
    assert decision.reuse_allowed is False


def test_open_license_allows_full_text_storage() -> None:
    decision = evaluate_license("cc by")
    assert decision.policy == IngestionPolicy.STORE_FULL_TEXT
    assert decision.reuse_allowed is True


def test_score_without_sources_is_very_low() -> None:
    result = score_evidence([])
    assert result.score == 0.0
    assert result.strength == EvidenceStrength.VERY_LOW


def test_score_rewards_guidelines_and_independent_sources() -> None:
    today = date(2025, 1, 1)
    weak = score_evidence(
        [
            EvidenceSourceInput(
                provider="pubmed",
                document_type=DocumentType.CASE_REPORT,
                source_category=SourceCategory.SCIENTIFIC_PUBLICATION,
                publication_date=date(2004, 1, 1),
                supports=True,
            )
        ],
        today=today,
    )
    strong = score_evidence(
        [
            EvidenceSourceInput(
                provider=provider,
                document_type=DocumentType.SYSTEMATIC_REVIEW,
                source_category=SourceCategory.CLINICAL_GUIDELINE,
                publication_date=date(2024, 1, 1),
                supports=True,
            )
            for provider in ("pubmed", "pmc", "europepmc", "who", "bookshelf")
        ],
        today=today,
    )
    assert strong.score > weak.score
    assert strong.strength == EvidenceStrength.VERY_HIGH
    assert "not a clinical probability" in strong.explanation["note"]


def test_contradicting_sources_reduce_the_score() -> None:
    supporting = EvidenceSourceInput(
        provider="pubmed",
        document_type=DocumentType.REVIEW,
        source_category=SourceCategory.SCIENTIFIC_PUBLICATION,
        publication_date=date(2024, 1, 1),
        supports=True,
    )
    contradicting = EvidenceSourceInput(
        provider="pmc",
        document_type=DocumentType.REVIEW,
        source_category=SourceCategory.SCIENTIFIC_PUBLICATION,
        publication_date=date(2024, 1, 1),
        supports=False,
    )
    assert (
        score_evidence([supporting, contradicting]).score
        < score_evidence([supporting]).score
    )


def test_recency_score_prefers_recent_publications() -> None:
    today = date(2025, 1, 1)
    assert recency_score(date(2024, 6, 1), today=today) == 1.0
    assert recency_score(date(1990, 1, 1), today=today) == 0.1
    assert recency_score(None) == 0.3


def _pack() -> EvidencePack:
    return EvidencePack(query="fever rash", generated_at=datetime.now(UTC))


def _citation(excerpt: str) -> Citation:
    return Citation(
        index=1,
        source_name="pubmed",
        document_title="Synthetic fixture",
        identifier="SYNTH-0001",
        excerpt=excerpt,
    )


def test_grounding_accepts_sentences_supported_by_their_citation() -> None:
    citation = _citation("Fever and rash are frequent early clinical features.")
    result = GroundingValidator().validate(
        "Fever and rash are frequent early clinical features. [1]", _pack(), [citation]
    )
    assert result.grounded is True
    assert result.unsupported_claims == []


def test_grounding_rejects_sentences_without_citation() -> None:
    citation = _citation("Fever and rash are frequent early clinical features.")
    result = GroundingValidator().validate(
        "The patient has meningitis.", _pack(), [citation]
    )
    assert result.grounded is False
    assert result.unsupported_claims == ["The patient has meningitis."]


def test_grounding_rejects_claims_the_cited_source_does_not_contain() -> None:
    citation = _citation("Fever and rash are frequent early clinical features.")
    result = GroundingValidator().validate(
        "Antibiotic prophylaxis eradicates the pathogen in every patient. [1]",
        _pack(),
        [citation],
    )
    assert result.grounded is False
    assert result.unsupported_claims
