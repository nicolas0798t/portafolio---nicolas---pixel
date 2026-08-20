from app.core.config import settings
from app.providers.embedding.base import EmbeddingProvider
from app.providers.embedding.deterministic import DeterministicEmbeddingProvider

_provider: EmbeddingProvider | None = None


def get_embedding_provider() -> EmbeddingProvider:
    global _provider
    if _provider is None:
        use_openai = (
            settings.embedding_provider == "openai"
            and not settings.mock_external_services
        )
        if use_openai:
            from app.providers.embedding.openai import OpenAIEmbeddingProvider

            _provider = OpenAIEmbeddingProvider()
        else:
            _provider = DeterministicEmbeddingProvider()
    return _provider


def set_embedding_provider(provider: EmbeddingProvider) -> None:
    global _provider
    _provider = provider


__all__ = [
    "DeterministicEmbeddingProvider",
    "EmbeddingProvider",
    "get_embedding_provider",
    "set_embedding_provider",
]
