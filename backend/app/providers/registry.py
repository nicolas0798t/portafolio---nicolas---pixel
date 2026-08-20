from app.core.config import settings
from app.providers.evidence.base import EvidenceProvider
from app.providers.evidence.bookshelf import BookshelfProvider
from app.providers.evidence.europepmc import EuropePMCProvider
from app.providers.evidence.mocks import (
    MockBookshelfProvider,
    MockEuropePMCProvider,
    MockPMCProvider,
    MockPubMedProvider,
    MockWHOProvider,
)
from app.providers.evidence.pmc import PMCProvider
from app.providers.evidence.pubmed import PubMedProvider
from app.providers.evidence.who import WHOProvider

_REAL_PROVIDERS: dict[str, type[EvidenceProvider]] = {
    "pubmed": PubMedProvider,
    "pmc": PMCProvider,
    "bookshelf": BookshelfProvider,
    "europepmc": EuropePMCProvider,
    "who": WHOProvider,
}

_MOCK_PROVIDERS: dict[str, type[EvidenceProvider]] = {
    "pubmed": MockPubMedProvider,
    "pmc": MockPMCProvider,
    "bookshelf": MockBookshelfProvider,
    "europepmc": MockEuropePMCProvider,
    "who": MockWHOProvider,
}


class ProviderRegistry:
    """Holds the enabled evidence providers for the current configuration."""

    def __init__(self) -> None:
        self._instances: dict[str, EvidenceProvider] = {}

    def enabled_names(self) -> list[str]:
        flags = {
            "pubmed": settings.pubmed_enabled,
            "pmc": settings.pmc_enabled,
            "bookshelf": settings.bookshelf_enabled,
            "europepmc": settings.europe_pmc_enabled,
            "who": settings.who_enabled,
        }
        return [name for name, enabled in flags.items() if enabled]

    def is_enabled(self, name: str) -> bool:
        return name in self.enabled_names()

    def get(self, name: str) -> EvidenceProvider | None:
        if not self.is_enabled(name):
            return None
        if name not in self._instances:
            table = (
                _MOCK_PROVIDERS if settings.mock_external_services else _REAL_PROVIDERS
            )
            provider_cls = table.get(name)
            if provider_cls is None:
                return None
            self._instances[name] = provider_cls()
        return self._instances[name]

    def all(self) -> list[EvidenceProvider]:
        providers = [self.get(name) for name in self.enabled_names()]
        return [provider for provider in providers if provider is not None]

    def register(self, provider: EvidenceProvider) -> None:
        """Override an instance (used by tests and by the worker processes)."""
        self._instances[provider.name] = provider

    async def aclose(self) -> None:
        for provider in self._instances.values():
            await provider.aclose()
        self._instances.clear()


_registry: ProviderRegistry | None = None


def get_provider_registry() -> ProviderRegistry:
    global _registry
    if _registry is None:
        _registry = ProviderRegistry()
    return _registry


def reset_provider_registry() -> None:
    global _registry
    _registry = None
