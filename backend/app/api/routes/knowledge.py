import uuid

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies import CurrentUser, DBSession
from app.core.exceptions import NotFoundError
from app.models.enums import EntityType, RelationType
from app.repositories.claims import ClaimRepository
from app.repositories.concepts import ConceptRepository
from app.schemas.claim import ClaimOut
from app.schemas.common import APIResponse, pagination_meta

router = APIRouter(prefix="/knowledge", tags=["knowledge"])


class ConceptOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    canonical_name: str
    entity_type: EntityType
    description: str | None = None


class RelationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    subject_concept_id: uuid.UUID
    object_concept_id: uuid.UUID
    relation_type: RelationType
    supporting_documents: int
    contradicting_documents: int
    confidence: float


class ConceptDetail(ConceptOut):
    synonyms: list[str] = Field(default_factory=list)
    relations: list[RelationOut] = Field(default_factory=list)


@router.get("", response_model=APIResponse[list[ConceptOut]])
async def list_concepts(
    user: CurrentUser,
    session: DBSession,
    search: str | None = Query(default=None, max_length=120),
    entity_type: EntityType | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> APIResponse[list[ConceptOut]]:
    repository = ConceptRepository(session)
    concepts, total = await repository.list_concepts(
        search=search,
        entity_type=entity_type,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    return APIResponse(
        data=[ConceptOut.model_validate(concept) for concept in concepts],
        meta=pagination_meta(page, page_size, total).model_dump(),
    )


@router.get("/{concept_id}", response_model=APIResponse[ConceptDetail])
async def get_concept(
    concept_id: uuid.UUID, user: CurrentUser, session: DBSession
) -> APIResponse[ConceptDetail]:
    repository = ConceptRepository(session)
    concept = await repository.get(concept_id)
    if concept is None:
        raise NotFoundError("Concept not found", details={"concept_id": str(concept_id)})
    relations = await repository.relations_for_subject(concept_id)
    detail = ConceptDetail(
        **ConceptOut.model_validate(concept).model_dump(),
        synonyms=[synonym.term for synonym in concept.synonyms],
        relations=[RelationOut.model_validate(relation) for relation in relations],
    )
    return APIResponse(data=detail)


@router.get("/{concept_id}/evidence", response_model=APIResponse[list[ClaimOut]])
async def concept_evidence(
    concept_id: uuid.UUID, user: CurrentUser, session: DBSession
) -> APIResponse[list[ClaimOut]]:
    """Claims (with provenance) in which this concept is the subject."""
    concepts = ConceptRepository(session)
    concept = await concepts.get(concept_id)
    if concept is None:
        raise NotFoundError("Concept not found", details={"concept_id": str(concept_id)})
    relations = await concepts.relations_for_subject(concept_id)
    claims = await ClaimRepository(session).claims_for_concepts(
        concept_id, [relation.object_concept_id for relation in relations]
    )
    return APIResponse(
        data=[ClaimOut.model_validate(claim) for claim in claims],
        meta={"total": len(claims)},
    )
