from app.models.enums import SourceCategory
from app.providers.evidence.base import EvidenceProvider
from app.providers.evidence.ncbi import NCBIClient
from app.providers.evidence.parsers import parse_books_esummary, parse_esearch_ids
from app.schemas.evidence import EvidenceDocument, FullTextPayload, SearchFilters


class BookshelfProvider(EvidenceProvider):
    """NCBI Bookshelf metadata.

    Bookshelf content is not uniformly reusable, so this provider exposes
    metadata only; full text ingestion is decided by the license policy.
    """

    name = "bookshelf"
    display_name = "NCBI Bookshelf"
    source_category = SourceCategory.MEDICAL_TEXTBOOK
    supports_full_text = False

    def __init__(self, client: NCBIClient | None = None) -> None:
        self._client = client or NCBIClient()

    async def search(self, query: str, filters: SearchFilters) -> list[EvidenceDocument]:
        payload = await self._client.esearch(
            "books", query, retmax=filters.limit, retstart=filters.offset
        )
        ids, _total = parse_esearch_ids(payload)
        if not ids:
            return []
        summary = await self._client.esummary("books", ids)
        return parse_books_esummary(summary)

    async def get_document(self, source_id: str) -> EvidenceDocument | None:
        summary = await self._client.esummary("books", [source_id])
        documents = parse_books_esummary(summary)
        return documents[0] if documents else None

    async def get_full_text(self, source_id: str) -> FullTextPayload | None:
        """Bookshelf full text is not retrieved: reference-only by policy."""
        return None

    async def aclose(self) -> None:
        await self._client.aclose()
