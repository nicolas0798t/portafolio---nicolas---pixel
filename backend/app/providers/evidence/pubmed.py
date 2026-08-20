from datetime import UTC, datetime

from app.models.enums import SourceCategory
from app.providers.evidence.base import EvidenceProvider
from app.providers.evidence.ncbi import NCBIClient
from app.providers.evidence.parsers import (
    parse_esearch_ids,
    parse_pubmed_article_set,
)
from app.schemas.evidence import EvidenceDocument, FullTextPayload, SearchFilters
from app.search.query_builder import build_pubmed_term


class PubMedProvider(EvidenceProvider):
    """PubMed access through the official NCBI E-utilities."""

    name = "pubmed"
    display_name = "PubMed"
    source_category = SourceCategory.SCIENTIFIC_PUBLICATION
    supports_full_text = False

    def __init__(self, client: NCBIClient | None = None) -> None:
        self._client = client or NCBIClient()

    async def search(self, query: str, filters: SearchFilters) -> list[EvidenceDocument]:
        term = build_pubmed_term(query, filters)
        payload = await self._client.esearch(
            "pubmed",
            term,
            retmax=filters.limit,
            retstart=filters.offset,
            mindate=filters.date_from.strftime("%Y/%m/%d") if filters.date_from else None,
            maxdate=filters.date_to.strftime("%Y/%m/%d") if filters.date_to else None,
        )
        ids, _total = parse_esearch_ids(payload)
        if not ids:
            return []
        xml_payload = await self._client.efetch("pubmed", ids)
        return parse_pubmed_article_set(xml_payload, retrieved_at=datetime.now(UTC))

    async def get_document(self, source_id: str) -> EvidenceDocument | None:
        xml_payload = await self._client.efetch("pubmed", [source_id])
        documents = parse_pubmed_article_set(xml_payload)
        return documents[0] if documents else None

    async def get_full_text(self, source_id: str) -> FullTextPayload | None:
        """PubMed itself never serves full text; PMC does."""
        return None

    async def linked_pmc_ids(self, pmids: list[str]) -> dict[str, str]:
        payload = await self._client.elink("pubmed", "pmc", pmids)
        mapping: dict[str, str] = {}
        for linkset in payload.get("linksets", []):
            source_ids = linkset.get("ids", [])
            for db in linkset.get("linksetdbs", []):
                links = db.get("links", [])
                if source_ids and links:
                    mapping[str(source_ids[0])] = f"PMC{links[0]}"
        return mapping

    async def aclose(self) -> None:
        await self._client.aclose()
