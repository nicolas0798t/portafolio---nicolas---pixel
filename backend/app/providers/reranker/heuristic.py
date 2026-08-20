from app.providers.reranker.base import RerankCandidate, RerankerProvider

SECTION_WEIGHTS = {
    "abstract": 1.0,
    "clinical findings": 1.0,
    "results": 0.95,
    "findings": 0.95,
    "diagnosis": 0.9,
    "discussion": 0.7,
    "methods": 0.5,
    "references": 0.2,
}

WEIGHTS = {
    "semantic": 0.30,
    "lexical": 0.20,
    "concept": 0.20,
    "source_quality": 0.12,
    "section": 0.08,
    "recency": 0.05,
    "evidence_type": 0.05,
}


class HeuristicReranker(RerankerProvider):
    """Transparent, explainable reranker combining evidence-aware signals."""

    name = "heuristic"

    def _section_score(self, section: str | None) -> float:
        if not section:
            return 0.6
        return SECTION_WEIGHTS.get(section.strip().lower(), 0.6)

    def rerank(
        self, query_concepts: list[str], candidates: list[RerankCandidate]
    ) -> list[tuple[RerankCandidate, float]]:
        total_concepts = max(len(query_concepts), 1)
        scored: list[tuple[RerankCandidate, float]] = []
        for candidate in candidates:
            concept_score = min(candidate.concept_matches / total_concepts, 1.0)
            score = (
                WEIGHTS["semantic"] * candidate.semantic_score
                + WEIGHTS["lexical"] * candidate.lexical_score
                + WEIGHTS["concept"] * concept_score
                + WEIGHTS["source_quality"] * candidate.source_quality
                + WEIGHTS["section"] * self._section_score(candidate.section)
                + WEIGHTS["recency"] * candidate.recency_score
                + WEIGHTS["evidence_type"] * candidate.evidence_type_score
            )
            scored.append((candidate, round(score, 4)))
        scored.sort(key=lambda item: item[1], reverse=True)
        return scored
