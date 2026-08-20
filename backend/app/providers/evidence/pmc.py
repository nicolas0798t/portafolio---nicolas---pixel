from app.models.enums import SourceCategory
from app.providers.evidence.base import EvidenceProvider
from app.providers.evidence.ncbi import NCBIClient
from app.providers.evidence.parsers import (
    parse_esearch_ids,
    parse_pmc_article_metadata,
    parse_pmc_full_text,
)
from app.schemas.evidence import EvidenceDocument, FullTextPayload, SearchFilters
from app.search.query_builder import build_pubmed_term


class PMCProvider(EvidenceProvider):
    """PubMed Central: metadata plus JATS full text when licensing allows."""

    name = "pmc"
    display_name = "PubMed Central"
    source_category = SourceCategory.SCIENTIFIC_PUBLICATION
    supports_full_text = True

    def __init__(self, client: NCBIClient | None = None) -> None:
        self._client = client or NCBIClient()

    @staticmethod
    def _numeric_id(source_id: str) -> str:
        return source_id.upper().removeprefix("PMC")

    async def search(self, query: str, filters: SearchFilters) -> list[EvidenceDocument]:
        term = build_pubmed_term(query, filters)
        payload = await self._client.esearch(
            "pmc", term, retmax=filters.limit, retstart=filters.offset
        )
        ids, _total = parse_esearch_ids(payload)
        documents: list[EvidenceDocument] = []
        for uid in ids:
            document = await self.get_document(uid)
            if document is not None:
                documents.append(document)
        return documents

    async def get_document(self, source_id: str) -> EvidenceDocument | None:
        xml_payload = await self._client.efetch("pmc", [self._numeric_id(source_id)])
        if not xml_payload:
            return None
        return parse_pmc_article_metadata(xml_payload)

    async def get_full_text(self, source_id: str) -> FullTextPayload | None:
        xml_payload = await self._client.efetch(
            "pmc", [self._numeric_id(source_id)], rettype="full"
        )
        if not xml_payload:
            return None
        return parse_pmc_full_text(xml_payload)

    async def aclose(self) -> None:
        await self._client.aclose()
