"""Mock evidence providers.

They implement exactly the same interface as the real providers and serve only
clearly synthetic fixtures, so no fabricated data can ever leak from a real
provider implementation.
"""

from app.clinical.lexicon import synonyms_for
from app.models.enums import SourceCategory
from app.providers.evidence.base import EvidenceProvider
from app.providers.evidence.fixtures import SYNTHETIC_DOCUMENTS, full_text_for
from app.schemas.evidence import EvidenceDocument, FullTextPayload, SearchFilters
from app.search.query_normalizer import normalize_query


class _BaseMockProvider(EvidenceProvider):
    provider_key = "mock"

    def _corpus(self) -> list[EvidenceDocument]:
        return [
            document.model_copy(update={"provider": self.name})
            for document in SYNTHETIC_DOCUMENTS
            if document.provider == self.provider_key
        ]

    async def search(self, query: str, filters: SearchFilters) -> list[EvidenceDocument]:
        try:
            findings = normalize_query(query).clinical_findings
        except Exception:
            findings = [query.lower()]
        terms = {
            synonym.lower() for finding in findings for synonym in synonyms_for(finding)
        }

        scored: list[tuple[int, EvidenceDocument]] = []
        for document in self._corpus():
            haystack = f"{document.title} {document.abstract or ''}".lower()
            full_text = full_text_for(document.external_id, self.name)
            if full_text is not None:
                haystack += " " + full_text.plain_text.lower()
            matches = sum(1 for term in terms if term in haystack)
            if matches:
                scored.append((matches, document))

        scored.sort(key=lambda item: (-item[0], item[1].external_id))
        results = [document for _score, document in scored]
        if filters.full_text_only:
            results = [item for item in results if item.full_text_available]
        if filters.document_types:
            results = [
                item for item in results if item.document_type in filters.document_types
            ]
        if filters.date_from:
            results = [
                item
                for item in results
                if item.publication_date and item.publication_date >= filters.date_from
            ]
        if filters.date_to:
            results = [
                item
                for item in results
                if item.publication_date and item.publication_date <= filters.date_to
            ]
        return results[filters.offset : filters.offset + filters.limit]

    async def get_document(self, source_id: str) -> EvidenceDocument | None:
        for document in self._corpus():
            if document.external_id == source_id:
                return document
        return None

    async def get_full_text(self, source_id: str) -> FullTextPayload | None:
        document = await self.get_document(source_id)
        if document is None:
            return None
        return full_text_for(source_id, self.name)


class MockPubMedProvider(_BaseMockProvider):
    name = "pubmed"
    display_name = "PubMed (mock)"
    provider_key = "pubmed"
    supports_full_text = False

    async def get_full_text(self, source_id: str) -> FullTextPayload | None:
        return None


class MockPMCProvider(_BaseMockProvider):
    name = "pmc"
    display_name = "PubMed Central (mock)"
    provider_key = "pmc"
    supports_full_text = True


class MockEuropePMCProvider(_BaseMockProvider):
    name = "europepmc"
    display_name = "Europe PMC (mock)"
    provider_key = "europepmc"
    supports_full_text = True


class MockBookshelfProvider(_BaseMockProvider):
    name = "bookshelf"
    display_name = "NCBI Bookshelf (mock)"
    provider_key = "bookshelf"
    source_category = SourceCategory.MEDICAL_TEXTBOOK
    supports_full_text = False

    async def get_full_text(self, source_id: str) -> FullTextPayload | None:
        return None


class MockWHOProvider(_BaseMockProvider):
    name = "who"
    display_name = "WHO (mock)"
    provider_key = "who"
    source_category = SourceCategory.PUBLIC_HEALTH_DOCUMENT
    supports_full_text = False

    async def get_full_text(self, source_id: str) -> FullTextPayload | None:
        return None
