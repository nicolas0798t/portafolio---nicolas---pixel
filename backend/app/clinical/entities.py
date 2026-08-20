"""Medical entity extraction abstraction.

The default extractor is deterministic and lexicon driven. A spaCy/scispaCy
extractor can be plugged in without changing callers.
"""

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.clinical.lexicon import all_terms, lookup
from app.core.config import settings
from app.models.enums import EntityType


@dataclass(frozen=True)
class ExtractedEntity:
    entity: str
    type: EntityType
    start: int
    end: int
    canonical: str
    extractor: str


class EntityExtractor(ABC):
    name: str = "base"

    @abstractmethod
    def extract(self, text: str) -> list[ExtractedEntity]: ...


class LexiconEntityExtractor(EntityExtractor):
    """Longest-match lexicon extractor preserving character offsets."""

    name = "rule-based-v1"

    def __init__(self) -> None:
        self._patterns = [
            (term, re.compile(rf"\b{re.escape(term)}\b", re.IGNORECASE))
            for term in all_terms()
        ]

    def extract(self, text: str) -> list[ExtractedEntity]:
        occupied: list[tuple[int, int]] = []
        entities: list[ExtractedEntity] = []
        for term, pattern in self._patterns:
            entry = lookup(term)
            if entry is None:
                continue
            for match in pattern.finditer(text):
                span = (match.start(), match.end())
                if any(span[0] < end and start < span[1] for start, end in occupied):
                    continue
                occupied.append(span)
                entities.append(
                    ExtractedEntity(
                        entity=match.group(0),
                        type=entry.entity_type,
                        start=span[0],
                        end=span[1],
                        canonical=entry.canonical,
                        extractor=self.name,
                    )
                )
        return sorted(entities, key=lambda item: item.start)


class SciSpacyEntityExtractor(EntityExtractor):
    """scispaCy-backed extractor. Requires the model to be installed."""

    name = "scispacy"

    def __init__(self, model: str = "en_core_sci_sm") -> None:
        import spacy  # imported lazily: heavy optional dependency

        self._nlp = spacy.load(model)
        self._model = model

    def extract(self, text: str) -> list[ExtractedEntity]:
        doc = self._nlp(text)
        entities: list[ExtractedEntity] = []
        for ent in doc.ents:
            entry = lookup(ent.text)
            entity_type = entry.entity_type if entry else EntityType.DISEASE
            entities.append(
                ExtractedEntity(
                    entity=ent.text,
                    type=entity_type,
                    start=ent.start_char,
                    end=ent.end_char,
                    canonical=entry.canonical if entry else ent.text.lower(),
                    extractor=f"{self.name}:{self._model}",
                )
            )
        return entities


_extractor: EntityExtractor | None = None


def get_entity_extractor() -> EntityExtractor:
    global _extractor
    if _extractor is None:
        if settings.mock_external_services:
            _extractor = LexiconEntityExtractor()
        else:
            try:
                _extractor = SciSpacyEntityExtractor()
            except Exception:
                _extractor = LexiconEntityExtractor()
    return _extractor


def set_entity_extractor(extractor: EntityExtractor) -> None:
    global _extractor
    _extractor = extractor
