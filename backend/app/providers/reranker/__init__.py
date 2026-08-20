from app.providers.reranker.base import RerankCandidate, RerankerProvider
from app.providers.reranker.heuristic import HeuristicReranker

_reranker: RerankerProvider | None = None


def get_reranker() -> RerankerProvider:
    global _reranker
    if _reranker is None:
        _reranker = HeuristicReranker()
    return _reranker


def set_reranker(reranker: RerankerProvider) -> None:
    global _reranker
    _reranker = reranker


__all__ = [
    "HeuristicReranker",
    "RerankCandidate",
    "RerankerProvider",
    "get_reranker",
    "set_reranker",
]
