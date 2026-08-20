import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.clinical.lexicon import synonyms_for
from app.models.clinical import (
    ChunkEntity,
    ClinicalConcept,
    ClinicalConceptSynonym,
    ConceptRelation,
)
from app.models.enums import EntityType, RelationType


class ConceptRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get(self, concept_id: uuid.UUID) -> ClinicalConcept | None:
        return await self.session.get(ClinicalConcept, concept_id)

    async def find(
        self, canonical_name: str, entity_type: EntityType
    ) -> ClinicalConcept | None:
        result = await self.session.execute(
            select(ClinicalConcept).where(
                ClinicalConcept.canonical_name == canonical_name,
                ClinicalConcept.entity_type == entity_type,
            )
        )
        return result.scalar_one_or_none()

    async def get_or_create(
        self, canonical_name: str, entity_type: EntityType
    ) -> ClinicalConcept:
        concept = await self.find(canonical_name, entity_type)
        if concept is not None:
            return concept
        concept = ClinicalConcept(canonical_name=canonical_name, entity_type=entity_type)
        self.session.add(concept)
        await self.session.flush()
        for term in synonyms_for(canonical_name):
            if term == canonical_name:
                continue
            self.session.add(ClinicalConceptSynonym(concept_id=concept.id, term=term))
        await self.session.flush()
        return concept

    async def list_concepts(
        self,
        *,
        entity_type: EntityType | None = None,
        search: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ClinicalConcept], int]:
        stmt = select(ClinicalConcept)
        if entity_type is not None:
            stmt = stmt.where(ClinicalConcept.entity_type == entity_type)
        if search:
            stmt = stmt.where(ClinicalConcept.canonical_name.ilike(f"%{search.lower()}%"))
        total = len((await self.session.execute(stmt)).scalars().all())
        result = await self.session.execute(
            stmt.order_by(ClinicalConcept.canonical_name).limit(limit).offset(offset)
        )
        return list(result.scalars().all()), total

    async def relations_for_concept(self, concept_id: uuid.UUID) -> list[ConceptRelation]:
        result = await self.session.execute(
            select(ConceptRelation).where(
                (ConceptRelation.subject_concept_id == concept_id)
                | (ConceptRelation.object_concept_id == concept_id)
            )
        )
        return list(result.scalars().all())

    async def find_relation(
        self,
        subject_id: uuid.UUID,
        object_id: uuid.UUID,
        relation_type: RelationType,
    ) -> ConceptRelation | None:
        result = await self.session.execute(
            select(ConceptRelation).where(
                ConceptRelation.subject_concept_id == subject_id,
                ConceptRelation.object_concept_id == object_id,
                ConceptRelation.relation_type == relation_type,
            )
        )
        return result.scalars().first()

    async def relations_for_subject(self, concept_id: uuid.UUID) -> list[ConceptRelation]:
        result = await self.session.execute(
            select(ConceptRelation).where(
                ConceptRelation.subject_concept_id == concept_id
            )
        )
        return list(result.scalars().all())

    async def relations_by_objects(
        self, object_ids: list[uuid.UUID]
    ) -> list[ConceptRelation]:
        if not object_ids:
            return []
        result = await self.session.execute(
            select(ConceptRelation).where(
                ConceptRelation.object_concept_id.in_(object_ids)
            )
        )
        return list(result.scalars().all())

    async def add_entities(self, entities: list[ChunkEntity]) -> None:
        self.session.add_all(entities)
        await self.session.flush()
