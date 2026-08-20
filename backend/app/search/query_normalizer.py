"""Query normalization: free text -> structured clinical findings.

This stage never diagnoses and never calls an LLM.
"""

import re

from pydantic import BaseModel, Field

from app.clinical.lexicon import all_terms, lookup
from app.core.exceptions import InvalidQueryError
from app.models.enums import EntityType

_NOISE_PATTERNS = (
    r"\bpatient (?:has|presents with|reports|complains of)\b",
    r"\bpresenting with\b",
    r"\bcomplains of\b",
    r"\bhistory of\b",
    r"\bwith\b",
    r"\bthe\b",
    r"\ba\b",
    r"\ban\b",
)
_SPLIT_PATTERN = re.compile(r"[,;]| and | plus |\+|\bAND\b")


class NormalizedConcept(BaseModel):
    term: str
    canonical: str
    entity_type: EntityType | None = None
    matched: bool = False


class NormalizedQuery(BaseModel):
    raw_query: str
    clinical_findings: list[str] = Field(default_factory=list)
    concepts: list[NormalizedConcept] = Field(default_factory=list)
    unmatched_terms: list[str] = Field(default_factory=list)


def _clean(text: str) -> str:
    lowered = text.lower().strip()
    for pattern in _NOISE_PATTERNS:
        lowered = re.sub(pattern, " ", lowered)
    return re.sub(r"\s+", " ", lowered).strip(" .")


def _extract_known_phrases(text: str) -> tuple[list[str], str]:
    found: list[tuple[int, str]] = []
    remaining = text
    for term in sorted(all_terms(), key=len, reverse=True):
        if len(term) < 4:
            continue
        pattern = re.compile(rf"\b{re.escape(term)}\b")
        if pattern.search(remaining):
            position = pattern.search(text)
            found.append((position.start() if position else len(text), term))
            remaining = pattern.sub(" ", remaining)
    # Findings follow the order in which they appear in the query.
    return [term for _, term in sorted(found)], remaining


def normalize_query(query: str) -> NormalizedQuery:
    if not query or not query.strip():
        raise InvalidQueryError("Query must not be empty")
    cleaned = _clean(query)
    if not cleaned:
        raise InvalidQueryError("Query does not contain searchable terms")

    phrases, remaining = _extract_known_phrases(cleaned)
    leftovers = [
        part.strip()
        for part in _SPLIT_PATTERN.split(remaining)
        if part.strip() and len(part.strip()) > 2
    ]

    findings: list[str] = []
    concepts: list[NormalizedConcept] = []
    unmatched: list[str] = []

    for phrase in phrases:
        entry = lookup(phrase)
        canonical = entry.canonical if entry else phrase
        if canonical in findings:
            continue
        findings.append(canonical)
        concepts.append(
            NormalizedConcept(
                term=phrase,
                canonical=canonical,
                entity_type=entry.entity_type if entry else None,
                matched=entry is not None,
            )
        )

    for leftover in leftovers:
        for token in leftover.split():
            entry = lookup(token)
            canonical = entry.canonical if entry else token
            if canonical in findings:
                continue
            findings.append(canonical)
            concepts.append(
                NormalizedConcept(
                    term=token,
                    canonical=canonical,
                    entity_type=entry.entity_type if entry else None,
                    matched=entry is not None,
                )
            )
            if entry is None:
                unmatched.append(token)

    if not findings:
        raise InvalidQueryError("No clinical findings could be extracted")

    return NormalizedQuery(
        raw_query=query.strip(),
        clinical_findings=findings,
        concepts=concepts,
        unmatched_terms=unmatched,
    )
