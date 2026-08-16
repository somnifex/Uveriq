from __future__ import annotations

import hashlib
import json
from uuid import UUID, uuid4

import psycopg

from pi_rag.graph import (
    EntityAlias,
    EntityAssertion,
    EntityMention,
    GraphCandidate,
    GraphProcessorIdentity,
    GraphProjection,
    RelationshipAssertion,
    StoredEntity,
    StoredRelationship,
)
from pi_rag.ingestion import IngestionIntegrityError, KnowledgeBaseAccessError


def _normalize(value: str) -> str:
    return " ".join(value.casefold().split())


def _identity(payload: dict[str, str]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class PostgresGraphRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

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
    ) -> GraphProjection:
        evidence_ids = tuple(
            dict.fromkeys(
                evidence_id
                for assertion in (*entities, *relationships)
                for evidence_id in assertion.evidence_ids
            )
        )
        mention_evidence_ids = tuple(
            dict.fromkeys(mention.evidence_id for mention in mentions)
        )
        if not set(mention_evidence_ids) <= set(evidence_ids):
            raise KnowledgeBaseAccessError("Graph mention Evidence is unavailable.")
        with psycopg.connect(self._database_url) as connection:
            allowed = connection.execute(
                "select 1 from knowledge_bases where id = %s and tenant_id = %s",
                (knowledge_base_id, tenant_id),
            ).fetchone()
            if allowed is None:
                raise KnowledgeBaseAccessError("Knowledge base is unavailable.")
            available_evidence = {
                row[0]
                for row in connection.execute(
                    """
                    select e.id
                    from evidence e
                    join canonical_documents c on c.id = e.canonical_document_id
                    join document_versions v on v.id = c.document_version_id
                    join documents d on d.id = v.document_id
                    join knowledge_bases k on k.id = d.knowledge_base_id
                    where e.id = any(%s) and k.id = %s and k.tenant_id = %s
                    """,
                    (list(evidence_ids), knowledge_base_id, tenant_id),
                ).fetchall()
            }
            if available_evidence != set(evidence_ids):
                raise KnowledgeBaseAccessError("Graph Evidence is unavailable.")

            stored_by_key: dict[str, StoredEntity] = {}
            for assertion in entities:
                normalized_name = _normalize(assertion.canonical_name)
                identity = _identity(
                    {
                        "knowledge_base_id": str(knowledge_base_id),
                        "normalized_name": normalized_name,
                        "entity_type": _normalize(assertion.entity_type),
                        "provider": processor.provider,
                        "model": processor.model,
                        "model_version": processor.model_version,
                        "configuration_sha256": processor.configuration_sha256,
                    }
                )
                row = connection.execute(
                    """
                    insert into entities
                        (id, knowledge_base_id, canonical_name, normalized_name, entity_type,
                         provider, model, model_version, configuration_sha256,
                         identity_sha256, confidence)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (knowledge_base_id, identity_sha256)
                    do update set identity_sha256 = excluded.identity_sha256
                    returning id, canonical_name, entity_type, normalized_name,
                              provider, model, model_version, configuration_sha256
                    """,
                    (
                        uuid4(), knowledge_base_id, assertion.canonical_name.strip(),
                        normalized_name, assertion.entity_type.strip(), processor.provider,
                        processor.model, processor.model_version,
                        processor.configuration_sha256, identity, assertion.confidence,
                    ),
                ).fetchone()
                expected = (
                    assertion.canonical_name.strip(), assertion.entity_type.strip(), normalized_name,
                    processor.provider, processor.model, processor.model_version,
                    processor.configuration_sha256,
                )
                if row[1:] != expected:
                    raise IngestionIntegrityError("Existing Entity differs for its identity.")
                stored = StoredEntity(row[0], row[1], row[2])
                stored_by_key[assertion.key] = stored
                for evidence_id in dict.fromkeys(assertion.evidence_ids):
                    connection.execute(
                        """
                        insert into entity_evidence (entity_id, evidence_id)
                        values (%s, %s) on conflict do nothing
                        """,
                        (stored.id, evidence_id),
                    )

            for mention in mentions:
                stored = stored_by_key[mention.entity_key]
                connection.execute(
                    """
                    insert into entity_mentions
                        (id, entity_id, evidence_id, mention_text, start_char, end_char)
                    values (%s, %s, %s, %s, %s, %s)
                    on conflict (entity_id, evidence_id, start_char, end_char)
                    do nothing
                    """,
                    (
                        uuid4(), stored.id, mention.evidence_id, mention.mention_text.strip(),
                        mention.start_char, mention.end_char,
                    ),
                )
            for alias in aliases:
                stored = stored_by_key[alias.entity_key]
                connection.execute(
                    """
                    insert into entity_aliases
                        (id, entity_id, alias, normalized_alias)
                    values (%s, %s, %s, %s)
                    on conflict (entity_id, normalized_alias) do nothing
                    """,
                    (uuid4(), stored.id, alias.alias.strip(), _normalize(alias.alias)),
                )

            stored_relationships: list[StoredRelationship] = []
            for assertion in relationships:
                source = stored_by_key[assertion.source_key]
                target = stored_by_key[assertion.target_key]
                predicate = assertion.predicate.strip()
                identity = _identity(
                    {
                        "knowledge_base_id": str(knowledge_base_id),
                        "source_entity_id": str(source.id),
                        "target_entity_id": str(target.id),
                        "predicate": _normalize(predicate),
                        "provider": processor.provider,
                        "model": processor.model,
                        "model_version": processor.model_version,
                        "configuration_sha256": processor.configuration_sha256,
                    }
                )
                row = connection.execute(
                    """
                    insert into relationships
                        (id, knowledge_base_id, source_entity_id, target_entity_id, predicate,
                         provider, model, model_version, configuration_sha256,
                         identity_sha256, confidence)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict (knowledge_base_id, identity_sha256)
                    do update set identity_sha256 = excluded.identity_sha256
                    returning id, source_entity_id, target_entity_id, predicate,
                              provider, model, model_version, configuration_sha256
                    """,
                    (
                        uuid4(), knowledge_base_id, source.id, target.id, predicate,
                        processor.provider, processor.model, processor.model_version,
                        processor.configuration_sha256, identity, assertion.confidence,
                    ),
                ).fetchone()
                expected = (
                    source.id, target.id, predicate, processor.provider, processor.model,
                    processor.model_version, processor.configuration_sha256,
                )
                if row[1:] != expected:
                    raise IngestionIntegrityError("Existing Relationship differs for its identity.")
                stored = StoredRelationship(row[0], row[1], row[2], row[3])
                stored_relationships.append(stored)
                for evidence_id in dict.fromkeys(assertion.evidence_ids):
                    connection.execute(
                        """
                        insert into relationship_evidence (relationship_id, evidence_id)
                        values (%s, %s) on conflict do nothing
                        """,
                        (stored.id, evidence_id),
                    )

            generation_id = connection.execute(
                """
                insert into graph_projection_generations
                    (id, knowledge_base_id, backend, schema_version, status)
                values (%s, %s, 'apache-age', '1', 'building')
                on conflict (knowledge_base_id, backend, schema_version)
                do update set status = 'building', last_error_code = null,
                              updated_at = current_timestamp
                returning id
                """,
                (uuid4(), knowledge_base_id),
            ).fetchone()[0]
        return GraphProjection(
            generation_id,
            knowledge_base_id,
            tuple(stored_by_key[assertion.key] for assertion in entities),
            tuple(stored_relationships),
        )

    def succeed(self, generation_id: UUID) -> None:
        with psycopg.connect(self._database_url) as connection:
            updated = connection.execute(
                """
                update graph_projection_generations g
                set status = 'ready',
                    item_count = (
                      select count(*) from entities e
                      where e.knowledge_base_id = g.knowledge_base_id
                    ) + (
                      select count(*) from relationships r
                      where r.knowledge_base_id = g.knowledge_base_id
                    ),
                    last_error_code = null, updated_at = current_timestamp
                where g.id = %s
                """,
                (generation_id,),
            ).rowcount
        if updated != 1:
            raise IngestionIntegrityError("Graph generation is unavailable.")

    def fail(self, generation_id: UUID, error_code: str) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                update graph_projection_generations
                set status = 'failed', last_error_code = %s, updated_at = current_timestamp
                where id = %s
                """,
                (error_code, generation_id),
            )

    def find_seed_entities(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        query: str,
        limit: int,
    ) -> tuple[UUID, ...]:
        with psycopg.connect(self._database_url) as connection:
            rows = connection.execute(
                """
                select distinct e.id, e.canonical_name
                from entities e
                join knowledge_bases k on k.id = e.knowledge_base_id
                join graph_projection_generations g
                  on g.knowledge_base_id = k.id and g.backend = 'apache-age'
                 and g.schema_version = '1' and g.status = 'ready'
                left join entity_aliases a on a.entity_id = e.id
                where k.id = %s and k.tenant_id = %s
                  and (position(lower(%s) in lower(e.canonical_name)) > 0
                       or position(lower(%s) in lower(coalesce(a.normalized_alias, ''))) > 0)
                order by e.canonical_name, e.id
                limit %s
                """,
                (knowledge_base_id, tenant_id, query, query, limit),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def resolve_candidates(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        relationship_ids: tuple[UUID, ...],
    ) -> tuple[GraphCandidate, ...]:
        if not relationship_ids:
            return ()
        with psycopg.connect(self._database_url) as connection:
            rows = connection.execute(
                """
                select r.id, r.source_entity_id, source.canonical_name,
                       r.target_entity_id, target.canonical_name,
                       r.predicate, r.confidence, re.evidence_id
                from relationships r
                join entities source on source.id = r.source_entity_id
                join entities target on target.id = r.target_entity_id
                join knowledge_bases k on k.id = r.knowledge_base_id
                join relationship_evidence re on re.relationship_id = r.id
                join evidence e on e.id = re.evidence_id
                join canonical_documents c on c.id = e.canonical_document_id
                join document_versions v on v.id = c.document_version_id
                join documents d on d.id = v.document_id
                where r.id = any(%s) and k.id = %s and k.tenant_id = %s
                  and d.knowledge_base_id = k.id
                order by r.id, re.evidence_id
                """,
                (list(relationship_ids), knowledge_base_id, tenant_id),
            ).fetchall()
        grouped: dict[UUID, GraphCandidate] = {}
        for row in rows:
            current = grouped.get(row[0])
            if current is None:
                grouped[row[0]] = GraphCandidate(
                    row[0], row[1], row[2], row[3], row[4], row[5], row[6], (row[7],)
                )
            else:
                grouped[row[0]] = GraphCandidate(
                    current.relationship_id,
                    current.source_entity_id,
                    current.source_name,
                    current.target_entity_id,
                    current.target_name,
                    current.predicate,
                    current.confidence,
                    (*current.evidence_ids, row[7]),
                )
        return tuple(
            grouped[relationship_id]
            for relationship_id in relationship_ids
            if relationship_id in grouped
        )
