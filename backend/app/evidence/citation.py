"""Citation engine: numbered, verifiable citations for every claim."""

from app.core.exceptions import UngroundedClaimError
from app.schemas.clinical import EvidenceChunkRef, EvidencePack
from app.schemas.evidence import Citation


class CitationService:
    def build(self, chunks: list[EvidenceChunkRef]) -> list[Citation]:
        citations: list[Citation] = []
        for index, chunk in enumerate(chunks, start=1):
            citations.append(
                Citation(
                    index=index,
                    source_name=chunk.source,
                    document_title=chunk.document_title,
                    identifier=chunk.identifier,
                    section=chunk.section,
                    url=chunk.url,
                    publication_date=chunk.publication_date,
                    excerpt=chunk.text,
                    document_id=chunk.document_id,
                    chunk_id=chunk.chunk_id,
                )
            )
        return citations

    def for_pack(self, pack: EvidencePack) -> list[Citation]:
        return self.build(pack.retrieved_chunks)

    def validate(self, citations: list[Citation], pack: EvidencePack) -> None:
        """Every citation must point to a chunk actually present in the pack."""
        known_chunks = {chunk.chunk_id for chunk in pack.retrieved_chunks}
        for citation in citations:
            if citation.chunk_id not in known_chunks:
                raise UngroundedClaimError(
                    "Citation references evidence that was not retrieved",
                    details={"identifier": citation.identifier},
                )


citation_service = CitationService()
