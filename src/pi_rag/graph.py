from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


_SHA256 = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True, slots=True)
class GraphProcessorIdentity:
    provider: str
    model: str
    model_version: str
    configuration_sha256: str

    def __post_init__(self) -> None:
        if not self.provider or not self.model or not self.model_version:
            raise ValueError("Graph processor identity is incomplete")
        if not _SHA256.fullmatch(self.configuration_sha256):
            raise ValueError("Graph processor configuration hash is invalid")


@dataclass(frozen=True, slots=True)
class EntityAssertion:
    key: str
    canonical_name: str
    entity_type: str
    evidence_ids: tuple[UUID, ...]
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if not self.key or not self.canonical_name.strip() or not self.entity_type.strip():
            raise ValueError("Entity assertion is incomplete")
        if not self.evidence_ids:
            raise ValueError("Entity assertion requires Evidence")
        if not 0 <= self.confidence <= 1:
            raise ValueError("Entity confidence is invalid")


@dataclass(frozen=True, slots=True)
class RelationshipAssertion:
    source_key: str
    target_key: str
    predicate: str
    evidence_ids: tuple[UUID, ...]
    confidence: float = 1.0

    def __post_init__(self) -> None:
        if not self.source_key or not self.target_key or not self.predicate.strip():
            raise ValueError("Relationship assertion is incomplete")
        if not self.evidence_ids:
            raise ValueError("Relationship assertion requires Evidence")
        if not 0 <= self.confidence <= 1:
            raise ValueError("Relationship confidence is invalid")


@dataclass(frozen=True, slots=True)
class EntityMention:
    entity_key: str
    mention_text: str
    evidence_id: UUID
    start_char: int
    end_char: int

    def __post_init__(self) -> None:
        if not self.entity_key or not self.mention_text.strip():
            raise ValueError("Entity mention is incomplete")
        if self.start_char < 0 or self.end_char <= self.start_char:
            raise ValueError("Entity mention span is invalid")


@dataclass(frozen=True, slots=True)
class EntityAlias:
    entity_key: str
    alias: str

    def __post_init__(self) -> None:
        if not self.entity_key or not self.alias.strip():
            raise ValueError("Entity alias is incomplete")


@dataclass(frozen=True, slots=True)
class StoredEntity:
    id: UUID
    canonical_name: str
    entity_type: str


@dataclass(frozen=True, slots=True)
class StoredRelationship:
    id: UUID
    source_entity_id: UUID
    target_entity_id: UUID
    predicate: str


@dataclass(frozen=True, slots=True)
class GraphProjection:
    generation_id: UUID
    knowledge_base_id: UUID
    entities: tuple[StoredEntity, ...]
    relationships: tuple[StoredRelationship, ...]


@dataclass(frozen=True, slots=True)
class GraphCandidate:
    relationship_id: UUID
    source_entity_id: UUID
    source_name: str
    target_entity_id: UUID
    target_name: str
    predicate: str
    confidence: float
    evidence_ids: tuple[UUID, ...]


class GraphRepository(Protocol):
    def persist(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        processor: GraphProcessorIdentity,
        entities: tuple[EntityAssertion, ...],
        relationships: tuple[RelationshipAssertion, ...],
        mentions: tuple[EntityMention, ...] = (),
        aliases: tuple[EntityAlias, ...] = (),
    ) -> GraphProjection: ...

    def succeed(self, generation_id: UUID) -> None: ...
    def fail(self, generation_id: UUID, error_code: str) -> None: ...
    def find_seed_entities(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        query: str,
        limit: int,
    ) -> tuple[UUID, ...]: ...
    def resolve_candidates(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        relationship_ids: tuple[UUID, ...],
    ) -> tuple[GraphCandidate, ...]: ...


class GraphBackend(Protocol):
    def upsert(self, projection: GraphProjection) -> None: ...
    def traverse(
        self,
        *,
        knowledge_base_id: UUID,
        seed_entity_ids: tuple[UUID, ...],
        max_hops: int,
        limit: int,
    ) -> tuple[UUID, ...]: ...


class GraphIndexService:
    def __init__(self, repository: GraphRepository, backend: GraphBackend) -> None:
        self._repository = repository
        self._backend = backend

    def index(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        processor: GraphProcessorIdentity,
        entities: tuple[EntityAssertion, ...],
        relationships: tuple[RelationshipAssertion, ...],
        mentions: tuple[EntityMention, ...] = (),
        aliases: tuple[EntityAlias, ...] = (),
    ) -> GraphProjection:
        if not entities or not relationships:
            raise ValueError("Graph assertions require entities and relationships")
        keys = {entity.key for entity in entities}
        if len(keys) != len(entities):
            raise ValueError("Entity assertion keys must be unique")
        if any(
            relationship.source_key not in keys or relationship.target_key not in keys
            for relationship in relationships
        ):
            raise ValueError("Relationship references an unknown entity key")
        if any(mention.entity_key not in keys for mention in mentions):
            raise ValueError("Mention references an unknown entity key")
        if any(alias.entity_key not in keys for alias in aliases):
            raise ValueError("Alias references an unknown entity key")
        projection = self._repository.persist(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            processor=processor,
            entities=entities,
            relationships=relationships,
            mentions=mentions,
            aliases=aliases,
        )
        try:
            self._backend.upsert(projection)
        except Exception:
            self._repository.fail(projection.generation_id, "backend_failure")
            raise
        self._repository.succeed(projection.generation_id)
        return projection


class GraphSearchService:
    def __init__(self, repository: GraphRepository, backend: GraphBackend) -> None:
        self._repository = repository
        self._backend = backend

    def search(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        query: str,
        max_hops: int = 2,
        limit: int = 20,
    ) -> tuple[GraphCandidate, ...]:
        if not query.strip() or len(query) > 500:
            raise ValueError("Graph query is invalid")
        if max_hops not in (1, 2) or limit < 1 or limit > 50:
            raise ValueError("Graph search budget is invalid")
        seeds = self._repository.find_seed_entities(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            query=query.strip(),
            limit=min(10, limit),
        )
        if not seeds:
            return ()
        relationship_ids = self._backend.traverse(
            knowledge_base_id=knowledge_base_id,
            seed_entity_ids=seeds,
            max_hops=max_hops,
            limit=limit,
        )
        candidates = self._repository.resolve_candidates(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            relationship_ids=relationship_ids,
        )
        return candidates[:limit]
