from __future__ import annotations

import hashlib
from uuid import UUID, uuid4

import psycopg

from uveriq.graph import (
    EntityAlias,
    EntityAssertion,
    EntityMention,
    GraphIndexService,
    GraphProcessorIdentity,
    GraphSearchService,
    RelationshipAssertion,
)
from uveriq.graph_age import ApacheAgeGraphBackend
from uveriq.graph_postgres import PostgresGraphRepository
from uveriq.ingestion import KnowledgeBaseAccessError
from uveriq.ingestion.integration_check import require_environment


TENANT_ID = UUID("10000000-0000-4000-8000-000000001601")
OTHER_TENANT_ID = UUID("10000000-0000-4000-8000-000000001602")
KNOWLEDGE_BASE_ID = UUID("20000000-0000-4000-8000-000000001601")
OTHER_KNOWLEDGE_BASE_ID = UUID("20000000-0000-4000-8000-000000001602")


def seed_evidence(
    connection: psycopg.Connection[object],
    *,
    tenant_id: UUID,
    knowledge_base_id: UUID,
    slug: str,
    text: str,
) -> UUID:
    document_id = uuid4()
    version_id = uuid4()
    source_id = uuid4()
    canonical_id = uuid4()
    node_id = uuid4()
    evidence_id = uuid4()
    digest = hashlib.sha256(text.encode()).hexdigest()
    connection.execute(
        "insert into knowledge_bases (id, tenant_id, slug, name) values (%s, %s, %s, %s)",
        (knowledge_base_id, tenant_id, slug, slug.title()),
    )
    connection.execute(
        "insert into documents (id, knowledge_base_id, external_key, title) "
        "values (%s, %s, %s, %s)",
        (document_id, knowledge_base_id, slug, f"{slug.title()} Policy"),
    )
    connection.execute(
        """
        insert into document_versions
            (id, document_id, version_number, source_checksum_sha256, status)
        values (%s, %s, 1, %s, 'ready')
        """,
        (version_id, document_id, digest),
    )
    connection.execute(
        """
        insert into source_files
            (id, document_version_id, object_key, media_type, byte_size,
             checksum_sha256, original_filename)
        values (%s, %s, %s, 'text/plain', %s, %s, %s)
        """,
        (source_id, version_id, f"graph/{source_id}", len(text), digest, f"{slug}.txt"),
    )
    connection.execute(
        """
        insert into canonical_documents
            (id, document_version_id, canonical_format, schema_version,
             parser_name, parser_version)
        values (%s, %s, 'pi-canonical-json', '1', 'graph-fixture', '1')
        """,
        (canonical_id, version_id),
    )
    connection.execute(
        """
        insert into document_nodes
            (id, canonical_document_id, ordinal, kind, content, source_location)
        values (%s, %s, 0, 'paragraph', %s, '{"section":"Graph"}'::jsonb)
        """,
        (node_id, canonical_id, text),
    )
    connection.execute(
        """
        insert into evidence
            (id, canonical_document_id, evidence_key_sha256, text, content_sha256)
        values (%s, %s, %s, %s, %s)
        """,
        (evidence_id, canonical_id, digest, text, digest),
    )
    connection.execute(
        """
        insert into evidence_spans
            (id, evidence_id, document_node_id, ordinal, start_char, end_char, source_location)
        values (%s, %s, %s, 0, 0, %s, '{"section":"Graph"}'::jsonb)
        """,
        (uuid4(), evidence_id, node_id, len(text)),
    )
    return evidence_id


def main() -> None:
    database_url = require_environment("DATABASE_URL")
    with psycopg.connect(database_url) as connection:
        evidence_id = seed_evidence(
            connection,
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            slug="graph",
            text="Alpha Policy is owned by Beta Team. Beta Team reports to Gamma Group.",
        )
        other_evidence_id = seed_evidence(
            connection,
            tenant_id=OTHER_TENANT_ID,
            knowledge_base_id=OTHER_KNOWLEDGE_BASE_ID,
            slug="private-graph",
            text="Other tenant private graph evidence.",
        )

    repository = PostgresGraphRepository(database_url)
    backend = ApacheAgeGraphBackend(database_url)
    processor = GraphProcessorIdentity("fixture", "graph-fixture", "1", "a" * 64)
    entities = (
        EntityAssertion("alpha", "Alpha Policy", "policy", (evidence_id,)),
        EntityAssertion("beta", "Beta Team", "team", (evidence_id,)),
        EntityAssertion("gamma", "Gamma Group", "group", (evidence_id,)),
    )
    relationships = (
        RelationshipAssertion("alpha", "beta", "OWNED_BY", (evidence_id,), 0.95),
        RelationshipAssertion("beta", "gamma", "REPORTS_TO", (evidence_id,), 0.9),
    )
    mentions = (
        EntityMention("alpha", "Alpha Policy", evidence_id, 0, 11),
    )
    aliases = (
        EntityAlias("alpha", "Alpha"),
    )
    indexer = GraphIndexService(repository, backend)
    first = indexer.index(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        processor=processor,
        entities=entities,
        relationships=relationships,
        mentions=mentions,
        aliases=aliases,
    )
    retry = indexer.index(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        processor=processor,
        entities=entities,
        relationships=relationships,
        mentions=mentions,
        aliases=aliases,
    )
    assert first.generation_id == retry.generation_id
    assert [item.id for item in first.entities] == [item.id for item in retry.entities]
    assert [item.id for item in first.relationships] == [item.id for item in retry.relationships]

    alias_candidates = GraphSearchService(repository, backend).search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="Alpha",
        max_hops=1,
        limit=10,
    )
    assert {candidate.predicate for candidate in alias_candidates} == {"OWNED_BY"}

    candidates = GraphSearchService(repository, backend).search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="Alpha Policy",
        max_hops=2,
        limit=10,
    )
    assert {candidate.predicate for candidate in candidates} == {"OWNED_BY", "REPORTS_TO"}
    assert all(candidate.evidence_ids == (evidence_id,) for candidate in candidates)
    assert GraphSearchService(repository, backend).search(
        tenant_id=OTHER_TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="Alpha Policy",
    ) == ()

    try:
        indexer.index(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            processor=processor,
            entities=(
                EntityAssertion("foreign", "Foreign Evidence", "test", (other_evidence_id,)),
                EntityAssertion("alpha", "Alpha Policy", "policy", (evidence_id,)),
            ),
            relationships=(
                RelationshipAssertion("alpha", "foreign", "INVALID", (other_evidence_id,)),
            ),
        )
    except KnowledgeBaseAccessError:
        pass
    else:
        raise AssertionError("Cross-knowledge-base graph Evidence was accepted")

    with psycopg.connect(database_url) as connection:
        counts = connection.execute(
            """
            select (select count(*) from entities where knowledge_base_id = %s),
                   (select count(*) from relationships where knowledge_base_id = %s),
                   (select count(*) from relationship_evidence re
                    join relationships r on r.id = re.relationship_id
                    where r.knowledge_base_id = %s),
                   (select item_count from graph_projection_generations
                    where knowledge_base_id = %s)
            """,
            (KNOWLEDGE_BASE_ID,) * 4,
        ).fetchone()
        connection.execute("load 'age'")
        connection.execute('set search_path = ag_catalog, "$user", public')
        properties = connection.execute(
            """
            select properties::text
            from cypher('uveriq', $$ match (entity:Entity) return properties(entity) $$)
                 as (properties agtype)
            """
        ).fetchall()
    assert counts == (3, 2, 2, 5)
    serialized_properties = "\n".join(row[0] for row in properties)
    assert "entity_id" in serialized_properties
    assert "knowledge_base_id" in serialized_properties
    assert "Alpha Policy" not in serialized_properties
    assert "private graph evidence" not in serialized_properties
    print("Evidence-linked Apache AGE graph integration check passed.")


if __name__ == "__main__":
    main()
