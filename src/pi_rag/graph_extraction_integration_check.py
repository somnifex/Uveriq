"""Integration check for the delivery graph extraction wiring.

Seeds canonical evidence for a knowledge base, then runs the
``DeliveryGraphIndexer`` with a deterministic fake LLM provider so the
extractor → ``GraphIndexService`` → AGE projection path is exercised end to
end without a real model call. Verifies that graph assertions bound to the
seeded evidence are persisted and queryable.
"""

from __future__ import annotations

import hashlib
from uuid import UUID, uuid4

import psycopg

from pi_rag.delivery_graph import (
    DeliveryGraphIndexer,
    PostgresGraphEvidenceLoader,
)
from pi_rag.graph import GraphIndexService, GraphProcessorIdentity, GraphSearchService
from pi_rag.graph_age import ApacheAgeGraphBackend
from pi_rag.graph_extractor import (
    ExtractedEvidence,
    LLMGraphExtractor,
)
from pi_rag.graph_postgres import PostgresGraphRepository
from pi_rag.ingestion.integration_check import require_environment
from pi_rag.providers.contracts import LLMRequest, LLMResult

TENANT_ID = UUID("10000000-0000-4000-8000-000000001611")
KNOWLEDGE_BASE_ID = UUID("20000000-0000-4000-8000-000000001611")


def seed_evidence(
    connection: psycopg.Connection[object],
    *,
    text: str,
) -> tuple[UUID, UUID]:
    document_id = uuid4()
    version_id = uuid4()
    source_id = uuid4()
    canonical_id = uuid4()
    node_id = uuid4()
    evidence_id = uuid4()
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    connection.execute(
        "insert into knowledge_bases (id, tenant_id, slug, name) values (%s, %s, 'extraction', 'Extraction')",
        (KNOWLEDGE_BASE_ID, TENANT_ID),
    )
    connection.execute(
        "insert into documents (id, knowledge_base_id, external_key, title) values (%s, %s, 'extraction', 'Extraction Policy')",
        (document_id, KNOWLEDGE_BASE_ID),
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
        values (%s, %s, %s, 'text/plain', %s, %s, 'extraction.txt')
        """,
        (source_id, version_id, f"extraction/{source_id}", len(text), digest),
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
    return (evidence_id, canonical_id)


class FakeLLMProvider:
    def __init__(self, *, text: str) -> None:
        self._text = text

    async def complete(self, request: LLMRequest) -> LLMResult:
        return LLMResult(text=self._text, model="graph-model", input_tokens=10, output_tokens=20)


def extraction_payload(evidence_id: UUID) -> str:
    import json

    return json.dumps(
        {
            "entities": [
                {
                    "key": "alpha",
                    "canonical_name": "Acme Retention Policy",
                    "entity_type": "policy",
                    "evidence_ids": [str(evidence_id)],
                    "confidence": 0.9,
                    "aliases": ["Acme Policy"],
                },
                {
                    "key": "beta",
                    "canonical_name": "Compliance Team",
                    "entity_type": "team",
                    "evidence_ids": [str(evidence_id)],
                },
            ],
            "relationships": [
                {
                    "source_key": "alpha",
                    "target_key": "beta",
                    "predicate": "OWNED_BY",
                    "evidence_ids": [str(evidence_id)],
                    "confidence": 0.8,
                }
            ],
        }
    )


def main() -> None:
    database_url = require_environment("DATABASE_URL")
    evidence_text = "Acme Retention Policy is owned by the Compliance Team."
    with psycopg.connect(database_url) as connection:
        evidence_id, canonical_id = seed_evidence(connection, text=evidence_text)

    processor = GraphProcessorIdentity("openai-compatible", "graph-model", "1", "a" * 64)
    extractor = LLMGraphExtractor(
        provider=FakeLLMProvider(text=extraction_payload(evidence_id)),
        processor=processor,
    )
    indexer = DeliveryGraphIndexer(
        evidence_loader=PostgresGraphEvidenceLoader(database_url),
        extractor=extractor,
        index_service=GraphIndexService(
            PostgresGraphRepository(database_url), ApacheAgeGraphBackend(database_url)
        ),
    )
    result = indexer.index(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        canonical_document_id=canonical_id,
    )
    assert result.projection is not None, "graph extraction produced no projection"
    assert result.error_code is None

    candidates = GraphSearchService(
        PostgresGraphRepository(database_url), ApacheAgeGraphBackend(database_url)
    ).search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="Acme",
        max_hops=2,
        limit=10,
    )
    assert {candidate.predicate for candidate in candidates} == {"OWNED_BY"}
    assert all(candidate.evidence_ids == (evidence_id,) for candidate in candidates)

    with psycopg.connect(database_url) as connection:
        aliases = connection.execute(
            """
            select count(*) from entity_aliases a
            join entities e on e.id = a.entity_id
            where e.knowledge_base_id = %s
            """,
            (KNOWLEDGE_BASE_ID,),
        ).fetchone()
    assert aliases[0] >= 1
    print("Graph extraction delivery wiring integration check passed.")


if __name__ == "__main__":
    main()
