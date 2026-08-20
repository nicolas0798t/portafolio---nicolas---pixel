import hashlib
import math
import re

from app.core.config import settings
from app.providers.embedding.base import EmbeddingProvider

_TOKEN_PATTERN = re.compile(r"[a-z0-9]+")


class DeterministicEmbeddingProvider(EmbeddingProvider):
    """Local hashing embedding (feature hashing over token n-grams).

    Deterministic, dependency-free and offline. It is a real embedding
    function - not a placeholder - so semantic search works without any
    external model, and it can be swapped for a hosted model at any time.
    """

    name = "deterministic"

    def __init__(self, dimensions: int | None = None, model: str | None = None) -> None:
        self.dimensions = dimensions or settings.embedding_dimensions
        self.model = model or settings.embedding_model

    def _vector(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        tokens = _TOKEN_PATTERN.findall(text.lower())
        features = list(tokens)
        features += [f"{a}_{b}" for a, b in zip(tokens, tokens[1:], strict=False)]
        for feature in features:
            digest = hashlib.sha256(feature.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]
