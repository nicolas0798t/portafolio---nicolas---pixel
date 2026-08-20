import json
from datetime import UTC, datetime
from typing import Any

from app.core.config import settings
from app.core.exceptions import SourceUnavailableError
from app.models.enums import DocumentType, SourceCategory
from app.providers.evidence.base import EvidenceProvider
from app.providers.evidence.parsers import parse_partial_date
from app.providers.http import ResilientHTTPClient
from app.schemas.evidence import EvidenceDocument, FullTextPayload, SearchFilters

GUIDELINE_HINTS = ("guideline", "recommendation", "guidance", "protocol")


class WHOProvider(EvidenceProvider):
    """WHO IRIS (DSpace) repository of publicly available WHO documents."""

    name = "who"
    display_name = "World Health Organization (IRIS)"
    source_category = SourceCategory.PUBLIC_HEALTH_DOCUMENT
    supports_full_text = False

    def __init__(self, http: ResilientHTTPClient | None = None) -> None:
        self._http = http or ResilientHTTPClient(
            settings.who_base_url, provider_name="who", requests_per_second=2.0
        )

    async def search(self, query: str, filters: SearchFilters) -> list[EvidenceDocument]:
        raw = await self._http.get_text(
            "/discover/search/objects",
            {"query": query, "size": filters.limit, "dsoType": "item"},
        )
        return self._parse_search(self._as_json(raw))

    async def get_document(self, source_id: str) -> EvidenceDocument | None:
        raw = await self._http.get_text(f"/core/items/{source_id}", {})
        payload = self._as_json(raw)
        return self._parse_item(payload)

    async def get_full_text(self, source_id: str) -> FullTextPayload | None:
        """WHO documents are distributed as PDFs; reference-only by policy."""
        return None

    def _parse_search(self, payload: dict[str, Any]) -> list[EvidenceDocument]:
        objects = (
            payload.get("_embedded", {})
            .get("searchResult", {})
            .get("_embedded", {})
            .get("objects", [])
        )
        documents: list[EvidenceDocument] = []
        for wrapper in objects:
            item = wrapper.get("_embedded", {}).get("indexableObject", {})
            document = self._parse_item(item)
            if document is not None:
                documents.append(document)
        return documents

    def _parse_item(self, item: dict[str, Any]) -> EvidenceDocument | None:
        item_id = item.get("uuid") or item.get("id")
        if not item_id:
            return None
        metadata = item.get("metadata", {})

        def first(key: str) -> str | None:
            values = metadata.get(key) or []
            return values[0].get("value") if values else None

        title = first("dc.title") or item.get("name") or ""
        if not title:
            return None
        authors = [
            entry.get("value", "") for entry in metadata.get("dc.contributor.author", [])
        ]
        lowered = title.lower()
        is_guideline = any(hint in lowered for hint in GUIDELINE_HINTS)
        handle = item.get("handle")
        return EvidenceDocument(
            provider=self.name,
            external_id=str(item_id),
            title=title,
            authors=[a for a in authors if a],
            publication_date=parse_partial_date(
                (first("dc.date.issued") or "").split("-")[0] or None
            ),
            document_type=(
                DocumentType.GUIDELINE
                if is_guideline
                else DocumentType.PUBLIC_HEALTH_DOCUMENT
            ),
            source_category=(
                SourceCategory.CLINICAL_GUIDELINE
                if is_guideline
                else SourceCategory.PUBLIC_HEALTH_DOCUMENT
            ),
            abstract=first("dc.description.abstract"),
            full_text_available=False,
            url=f"{settings.who_public_base_url}/handle/{handle}" if handle else None,
            publisher=first("dc.publisher") or "World Health Organization",
            license=first("dc.rights"),
            reuse_allowed=False,
            language=(first("dc.language.iso") or "en")[:2],
            retrieved_at=datetime.now(UTC),
            source_metadata={"handle": handle},
        )

    @staticmethod
    def _as_json(raw: str) -> dict[str, Any]:
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise SourceUnavailableError(
                "WHO IRIS returned a non-JSON payload", details={"provider": "who"}
            ) from exc

    async def aclose(self) -> None:
        await self._http.aclose()
