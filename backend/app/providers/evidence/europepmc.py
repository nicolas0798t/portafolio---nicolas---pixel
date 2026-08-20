import json

from app.core.exceptions import SourceUnavailableError
from app.models.enums import SourceCategory
from app.providers.evidence.base import EvidenceProvider
from app.providers.evidence.parsers import (
    parse_europepmc_search,
    parse_pmc_full_text,
)
from app.providers.http import ResilientHTTPClient
from app.schemas.evidence import EvidenceDocument, FullTextPayload, SearchFilters

EUROPE_PMC_BASE_URL = "https://www.ebi.ac.uk/europepmc/webservices/rest"


class EuropePMCProvider(EvidenceProvider):
    """Europe PMC: independent source and fallback for PubMed/PMC."""

    name = "europepmc"
    display_name = "Europe PMC"
    source_category = SourceCategory.SCIENTIFIC_PUBLICATION
    supports_full_text = True

    def __init__(self, http: ResilientHTTPClient | None = None) -> None:
        self._http = http or ResilientHTTPClient(
            EUROPE_PMC_BASE_URL, provider_name="europepmc", requests_per_second=5.0
        )

    async def search(self, query: str, filters: SearchFilters) -> list[EvidenceDocument]:
        parts = [query]
        if filters.date_from or filters.date_to:
            start = filters.date_from.isoformat() if filters.date_from else "1900-01-01"
            end = filters.date_to.isoformat() if filters.date_to else "3000-01-01"
            parts.append(f"(FIRST_PDATE:[{start} TO {end}])")
        if filters.full_text_only:
            parts.append("(HAS_FT:Y)")
        raw = await self._http.get_text(
            "/search",
            {
                "query": " AND ".join(parts),
                "format": "json",
                "pageSize": filters.limit,
                "resultType": "core",
                "cursorMark": "*",
            },
        )
        return parse_europepmc_search(self._as_json(raw))

    async def get_document(self, source_id: str) -> EvidenceDocument | None:
        raw = await self._http.get_text(
            "/search",
            {"query": f"EXT_ID:{source_id}", "format": "json", "resultType": "core"},
        )
        documents = parse_europepmc_search(self._as_json(raw))
        return documents[0] if documents else None

    async def get_full_text(self, source_id: str) -> FullTextPayload | None:
        pmcid = source_id if source_id.upper().startswith("PMC") else f"PMC{source_id}"
        raw = await self._http.get_text(f"/{pmcid}/fullTextXML", {})
        if not raw.strip():
            return None
        payload = parse_pmc_full_text(raw)
        if payload is not None:
            payload.provider = self.name
        return payload

    @staticmethod
    def _as_json(raw: str) -> dict:
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise SourceUnavailableError(
                "Europe PMC returned a non-JSON payload",
                details={"provider": "europepmc"},
            ) from exc

    async def aclose(self) -> None:
        await self._http.aclose()
