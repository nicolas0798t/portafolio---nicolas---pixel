from app.core.config import settings
from app.providers.llm.base import LLMGeneration, LLMProvider
from app.providers.llm.mock import MockLLMProvider

_provider: LLMProvider | None = None


def get_llm_provider() -> LLMProvider:
    global _provider
    if _provider is None:
        if settings.llm_provider == "openai" and not settings.mock_external_services:
            from app.providers.llm.openai import OpenAILLMProvider

            _provider = OpenAILLMProvider()
        else:
            _provider = MockLLMProvider()
    return _provider


def set_llm_provider(provider: LLMProvider) -> None:
    global _provider
    _provider = provider


__all__ = [
    "LLMGeneration",
    "LLMProvider",
    "MockLLMProvider",
    "get_llm_provider",
    "set_llm_provider",
]
