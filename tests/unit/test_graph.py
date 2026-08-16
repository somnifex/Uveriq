from __future__ import annotations

from dataclasses import replace
from uuid import UUID

import pytest

from uveriq.graph import (
    EntityAssertion,
    GraphCandidate,
    GraphIndexService,
    GraphProcessorIdentity,
    GraphProjection,
    GraphSearchService,
    RelationshipAssertion,
    StoredEntity,
    StoredRelationship,
)


TENANT_ID = UUID("10000000-0000-4000-8000-000000000001")
KNOWLEDGE_BASE_ID = UUID("20000000-0000-4000-8000-000000000001")
EVIDENCE_ID = UUID("30000000-0000-4000-8000-000000000001")
SOURCE_ID = UUID("40000000-0000-4000-8000-000000000001")
TARGET_ID = UUID("50000000-0000-4000-8000-000000000001")
RELATIONSHIP_ID = UUID("60000000-0000-4000-8000-000000000001")
GENERATION_ID = UUID("70000000-0000-4000-8000-000000000001")
PROCESSOR = GraphProcessorIdentity("fixture", "graph-fixture", "1", "a" * 64)
ENTITIES = (
    EntityAssertion("policy", "Retention Policy", "policy", (EVIDENCE_ID,)),
    EntityAssertion("period", "Seven Years", "duration", (EVIDENCE_ID,)),
)
RELATIONSHIPS = (
    RelationshipAssertion("policy", "period", "RETAINED_FOR", (EVIDENCE_ID,), 0.9),
)
PROJECTION = GraphProjection(
    GENERATION_ID,
    KNOWLEDGE_BASE_ID,
    (
        StoredEntity(SOURCE_ID, "Retention Policy", "policy"),
        StoredEntity(TARGET_ID, "Seven Years", "duration"),
    ),
    (StoredRelationship(RELATIONSHIP_ID, SOURCE_ID, TARGET_ID, "RETAINED_FOR"),),
)
CANDIDATE = GraphCandidate(
    RELATIONSHIP_ID,
    SOURCE_ID,
    "Retention Policy",
    TARGET_ID,
    "Seven Years",
    "RETAINED_FOR",
    0.9,
    (EVIDENCE_ID,),
)


class FakeRepository:
    def __init__(self) -> None:
        self.succeeded: list[UUID] = []
        self.failed: list[tuple[UUID, str]] = []
        self.resolved: tuple[UUID, ...] = ()

    def persist(self, **_: object) -> GraphProjection:
        return PROJECTION

    def succeed(self, generation_id: UUID) -> None:
        self.succeeded.append(generation_id)

    def fail(self, generation_id: UUID, error_code: str) -> None:
        self.failed.append((generation_id, error_code))

    def find_seed_entities(self, **_: object) -> tuple[UUID, ...]:
        return (SOURCE_ID,)

    def resolve_candidates(
        self, *, relationship_ids: tuple[UUID, ...], **_: object
    ) -> tuple[GraphCandidate, ...]:
        self.resolved = relationship_ids
        return (CANDIDATE,) if RELATIONSHIP_ID in relationship_ids else ()


class FakeBackend:
    def __init__(self, *, fail: bool = False) -> None:
        self.fail = fail
        self.projections: list[GraphProjection] = []
        self.traversals: list[tuple[int, int]] = []

    def upsert(self, projection: GraphProjection) -> None:
        if self.fail:
            raise RuntimeError("backend failed")
        self.projections.append(projection)

    def traverse(self, **arguments: object) -> tuple[UUID, ...]:
        self.traversals.append((int(arguments["max_hops"]), int(arguments["limit"])))
        return (RELATIONSHIP_ID, UUID("80000000-0000-4000-8000-000000000001"))


def test_graph_index_preserves_distinct_entities_relationships_and_evidence() -> None:
    repository = FakeRepository()
    backend = FakeBackend()

    result = GraphIndexService(repository, backend).index(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        processor=PROCESSOR,
        entities=ENTITIES,
        relationships=RELATIONSHIPS,
    )

    assert result == PROJECTION
    assert backend.projections == [PROJECTION]
    assert repository.succeeded == [GENERATION_ID]
    assert ENTITIES[0].evidence_ids == (EVIDENCE_ID,)
    assert RELATIONSHIPS[0].evidence_ids == (EVIDENCE_ID,)


def test_graph_backend_failure_marks_generation_without_swallowing_error() -> None:
    repository = FakeRepository()

    with pytest.raises(RuntimeError, match="backend failed"):
        GraphIndexService(repository, FakeBackend(fail=True)).index(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            processor=PROCESSOR,
            entities=ENTITIES,
            relationships=RELATIONSHIPS,
        )

    assert repository.failed == [(GENERATION_ID, "backend_failure")]


def test_graph_search_returns_only_relationally_resolved_evidence_candidates() -> None:
    repository = FakeRepository()
    backend = FakeBackend()

    results = GraphSearchService(repository, backend).search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="Retention Policy",
        max_hops=2,
        limit=10,
    )

    assert results == (CANDIDATE,)
    assert backend.traversals == [(2, 10)]
    assert repository.resolved == (
        RELATIONSHIP_ID,
        UUID("80000000-0000-4000-8000-000000000001"),
    )
    assert results[0].evidence_ids


def test_graph_contract_rejects_unlinked_or_unbounded_assertions() -> None:
    with pytest.raises(ValueError, match="requires Evidence"):
        replace(ENTITIES[0], evidence_ids=())
    with pytest.raises(ValueError, match="requires Evidence"):
        replace(RELATIONSHIPS[0], evidence_ids=())
    with pytest.raises(ValueError, match="budget"):
        GraphSearchService(FakeRepository(), FakeBackend()).search(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            query="retention",
            max_hops=3,
        )


def test_graph_index_rejects_relationships_to_unknown_entity_keys() -> None:
    with pytest.raises(ValueError, match="unknown entity"):
        GraphIndexService(FakeRepository(), FakeBackend()).index(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            processor=PROCESSOR,
            entities=ENTITIES,
            relationships=(
                replace(RELATIONSHIPS[0], target_key="missing"),
            ),
        )
