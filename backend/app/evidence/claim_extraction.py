"""Deterministic claim extraction from evidence text.

Claims are extracted from source sentences only. The extractor records the
exact sentence as the excerpt, so every claim keeps a verifiable provenance.
"""

import re
from dataclasses import dataclass

from app.clinical.entities import ExtractedEntity, get_entity_extractor
from app.models.enums import ClaimType, EntityType, EvidenceRelationship, RelationType

SUBJECT_TYPES = {EntityType.DISEASE, EntityType.PATHOGEN}

RELATION_PATTERNS: tuple[tuple[str, RelationType], ...] = (
    (r"presents? with", RelationType.PRESENTS_WITH),
    (r"presenting with", RelationType.PRESENTS_WITH),
    (r"characteri[sz]ed by", RelationType.PRESENTS_WITH),
    (r"(?:is |are )?associated with", RelationType.ASSOCIATED_WITH),
    (r"(?:is |are )?diagnosed (?:by|with|using)", RelationType.DIAGNOSED_BY),
    (r"(?:is |are )?confirmed by", RelationType.DIAGNOSED_BY),
    (r"(?:is |are )?treated with", RelationType.TREATED_WITH),
    (r"treatment with", RelationType.TREATED_WITH),
    (r"affects?", RelationType.AFFECTS),
)

NEGATION_PATTERNS = (
    r"\bnot\b",
    r"\bno\b",
    r"\bnever\b",
    r"\bwithout\b",
    r"\bunlikely\b",
    r"\brarely\b",
    r"\buncommon\b",
    r"\babsence of\b",
    r"\bdoes not\b",
    r"\bdo not\b",
)

RELATION_CLAIM_TYPE = {
    RelationType.PRESENTS_WITH: ClaimType.DIAGNOSIS_SUPPORT,
    RelationType.ASSOCIATED_WITH: ClaimType.ASSOCIATION,
    RelationType.DIAGNOSED_BY: ClaimType.DIAGNOSIS_SUPPORT,
    RelationType.TREATED_WITH: ClaimType.TREATMENT,
    RelationType.AFFECTS: ClaimType.ASSOCIATION,
}

RELATION_VERB = {
    RelationType.PRESENTS_WITH: "presents with",
    RelationType.ASSOCIATED_WITH: "is associated with",
    RelationType.DIAGNOSED_BY: "is diagnosed by",
    RelationType.TREATED_WITH: "is treated with",
    RelationType.AFFECTS: "affects",
}

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+")


@dataclass(frozen=True)
class ExtractedClaim:
    claim_text: str
    claim_type: ClaimType
    relation_type: RelationType
    subject: str
    object: str
    subject_type: EntityType
    object_type: EntityType
    relationship: EvidenceRelationship
    excerpt: str
    support_level: float


def _is_negated(text: str) -> bool:
    return any(re.search(pattern, text) for pattern in NEGATION_PATTERNS)


def _entities_between(
    entities: list[ExtractedEntity], start: int, end: int
) -> list[ExtractedEntity]:
    return [entity for entity in entities if start <= entity.start < end]


def extract_claims_from_text(text: str) -> list[ExtractedClaim]:
    extractor = get_entity_extractor()
    claims: list[ExtractedClaim] = []
    seen: set[tuple[str, str, RelationType, EvidenceRelationship]] = set()

    for sentence in _SENTENCE_SPLIT.split(text):
        sentence = sentence.strip()
        if not sentence:
            continue
        entities = extractor.extract(sentence)
        if not entities:
            continue
        lowered = sentence.lower()

        for pattern, relation_type in RELATION_PATTERNS:
            for match in re.finditer(rf"\b(?:{pattern})\b", lowered):
                subjects = [
                    entity
                    for entity in _entities_between(entities, 0, match.start())
                    if entity.type in SUBJECT_TYPES
                ]
                if not subjects:
                    continue
                subject = subjects[-1]
                objects = [
                    entity
                    for entity in _entities_between(entities, match.end(), len(sentence))
                    if entity.canonical != subject.canonical
                ]
                if not objects:
                    continue
                negated = _is_negated(lowered[: match.end()])
                relationship = (
                    EvidenceRelationship.CONTRADICTS
                    if negated
                    else EvidenceRelationship.SUPPORTS
                )
                for obj in objects:
                    key = (subject.canonical, obj.canonical, relation_type, relationship)
                    if key in seen:
                        continue
                    seen.add(key)
                    claims.append(
                        ExtractedClaim(
                            claim_text=(
                                f"{subject.canonical.capitalize()} "
                                f"{RELATION_VERB[relation_type]} {obj.canonical}"
                            ),
                            claim_type=RELATION_CLAIM_TYPE[relation_type],
                            relation_type=relation_type,
                            subject=subject.canonical,
                            object=obj.canonical,
                            subject_type=subject.type,
                            object_type=obj.type,
                            relationship=relationship,
                            excerpt=sentence,
                            support_level=0.6 if negated else 0.8,
                        )
                    )
    return claims
