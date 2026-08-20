import uuid

from fastapi import APIRouter, Query

from app.api.dependencies import Audit, ClientIP, CurrentUser, Evidence
from app.models.enums import AuditAction
from app.schemas.common import APIResponse, pagination_meta
from app.schemas.evidence import (
    EvidenceDocumentDetail,
    EvidenceSearchRequest,
    EvidenceSearchResponse,
    SearchFilters,
    SourceProvenance,
)

router = APIRouter(prefix="/evidence", tags=["evidence"])


@router.get("/search", response_model=APIResponse[EvidenceSearchResponse])
async def search_evidence(
    user: CurrentUser,
    service: Evidence,
    audit: Audit,
    client_ip: ClientIP,
    query: str = Query(min_length=2, max_length=512),
    sources: list[str] | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    full_text_only: bool = Query(default=False),
) -> APIResponse[EvidenceSearchResponse]:
    """Search biomedical literature across the enabled evidence providers."""
    request = EvidenceSearchRequest(
        query=query,
        sources=sources or ["pubmed", "pmc", "europepmc"],
        page=page,
        page_size=page_size,
        filters=SearchFilters(full_text_only=full_text_only),
    )
    response, total = await service.search(request)
    await audit.record(
        action=AuditAction.SEARCH,
        resource="evidence",
        user_id=user.id,
        client_ip=client_ip,
        metadata={"query": query, "sources": response.sources_queried},
    )
    return APIResponse(
        data=response,
        meta=pagination_meta(page, page_size, total).model_dump(),
    )


@router.get("/{document_id}", response_model=APIResponse[EvidenceDocumentDetail])
async def get_evidence_document(
    document_id: uuid.UUID,
    user: CurrentUser,
    service: Evidence,
    audit: Audit,
    client_ip: ClientIP,
) -> APIResponse[EvidenceDocumentDetail]:
    document = await service.get_document(document_id)
    await audit.record(
        action=AuditAction.EVIDENCE_VIEWED,
        resource="document",
        user_id=user.id,
        resource_id=str(document_id),
        client_ip=client_ip,
    )
    return APIResponse(data=EvidenceDocumentDetail.model_validate(document))


@router.get("/{document_id}/sources", response_model=APIResponse[list[SourceProvenance]])
async def get_evidence_sources(
    document_id: uuid.UUID, user: CurrentUser, service: Evidence
) -> APIResponse[list[SourceProvenance]]:
    """Return the provenance records (section level excerpts) of a document."""
    provenance = await service.sources_for_document(document_id)
    return APIResponse(data=provenance, meta={"total": len(provenance)})
