from abc import ABC, abstractmethod

from app.models.enums import SourceCategory
from app.schemas.evidence import EvidenceDocument, FullTextPayload, SearchFilters


class EvidenceProvider(ABC):
    """Contract every evidence source (real or mock) must implement."""

    name: str = "unknown"
    display_name: str = "Unknown"
    source_category: SourceCategory = SourceCategory.SCIENTIFIC_PUBLICATION
    supports_full_text: bool = False

    @abstractmethod
    async def search(
        self, query: str, filters: SearchFilters
    ) -> list[EvidenceDocument]: ...

    @abstractmethod
    async def get_document(self, source_id: str) -> EvidenceDocument | None: ...

    @abstractmethod
    async def get_full_text(self, source_id: str) -> FullTextPayload | None: ...

    async def health(self) -> str:
        return "ok"

    async def aclose(self) -> None:
        return None
