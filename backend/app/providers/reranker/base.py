from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass
class RerankCandidate:
    chunk_id: str
    document_id: str
    text: str
    section: str | None
    lexical_score: float
    semantic_score: float
    source_quality: float
    recency_score: float
    concept_matches: int
    evidence_type_score: float


class RerankerProvider(ABC):
    name: str = "base"

    @abstractmethod
    def rerank(
        self, query_concepts: list[str], candidates: list[RerankCandidate]
    ) -> list[tuple[RerankCandidate, float]]: ...
