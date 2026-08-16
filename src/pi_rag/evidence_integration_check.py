from __future__ import annotations

from uuid import UUID

import psycopg

from pi_rag.chunking import ParentChildChunker, ProjectionService
from pi_rag.chunking_postgres import PostgresProjectionRepository
from pi_rag.domain import ChunkingStrategy, search_response_to_wire
from pi_rag.evidence import EvidenceResponseAssembler
from pi_rag.evidence_postgres import PostgresEvidenceRepository
from pi_rag.ingestion import (
    CanonicalizationService,
    KnowledgeBaseAccessError,
    ParserRegistry,
    PlainTextParser,
    RetainSourceCommand,
    SourceRetentionService,
)
from pi_rag.ingestion.canonical_postgres import PostgresCanonicalRepository
from pi_rag.ingestion.integration_check import create_bucket, require_environment
from pi_rag.ingestion.postgres import PostgresSourceIngestionRepository
from pi_rag.opensearch_bm25 import OpenSearchBM25Backend
from pi_rag.profiles import ProfileService, ProfileSpec
from pi_rag.profiles_postgres import PostgresProfileRepository
from pi_rag.retrieval import BM25SearchService, LexicalIndexService
from pi_rag.retrieval_postgres import PostgresIndexGenerationRepository
from pi_rag.retrieval_postgres import PostgresPublicationRepository
from pi_rag.delivery_postgres import PostgresDeliveryRepository
from pi_rag.storage import S3ObjectStore

TENANT_ID = UUID("10000000-0000-0000-0000-000000001401")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000001401")


def main() -> None:
    database_url = require_environment("DATABASE_URL")
    opensearch_url = require_environment("OPENSEARCH_URL")
    endpoint = require_environment("OBJECT_STORAGE_ENDPOINT")
    access_key = require_environment("OBJECT_STORAGE_ACCESS_KEY")
    secret_key = require_environment("OBJECT_STORAGE_SECRET_KEY")
    bucket = require_environment("OBJECT_STORAGE_BUCKET")
    create_bucket(endpoint, access_key, secret_key, bucket)
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "insert into knowledge_bases (id, tenant_id, slug, name) values (%s, %s, 'evidence', 'Evidence')",
            (KNOWLEDGE_BASE_ID, TENANT_ID),
        )
    source_content = b"retain canonical evidence for every citation\n\nsource files remain immutable"
    store = S3ObjectStore(
        endpoint_url=endpoint,
        access_key=access_key,
        secret_key=secret_key,
        bucket=bucket,
    )
    retained = SourceRetentionService(store, PostgresSourceIngestionRepository(database_url)).retain(
        RetainSourceCommand(
            TENANT_ID,
            KNOWLEDGE_BASE_ID,
            "citation-policy",
            "Citation Policy",
            "citation.txt",
            "text/plain",
            source_content,
        )
    )
    canonical = CanonicalizationService(
        store,
        PostgresCanonicalRepository(database_url),
        ParserRegistry((PlainTextParser(),)),
    ).canonicalize(tenant_id=TENANT_ID, source_file_id=retained.source_file_id)
    profile = ProfileService(PostgresProfileRepository(database_url)).create(
        ProfileSpec(
            TENANT_ID,
            KNOWLEDGE_BASE_ID,
            "evidence",
            ChunkingStrategy.PARENT_CHILD,
            {"parent_max_tokens": 8, "child_max_tokens": 4, "child_overlap_tokens": 1},
        )
    )
    projection = ProjectionService(
        PostgresProjectionRepository(database_url), ParentChildChunker()
    ).project(
        tenant_id=TENANT_ID,
        canonical_document_id=canonical.canonical_document_id,
        ingestion_profile_id=profile.id,
    )
    backend = OpenSearchBM25Backend(opensearch_url)
    generation = LexicalIndexService(
        PostgresIndexGenerationRepository(database_url), backend
    ).index(
        tenant_id=TENANT_ID,
        projection_id=projection.projection_id,
        build_key="evidence-integration-build",
    )
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "update document_versions set status = 'ready' where id = %s",
            (retained.document_version_id,),
        )
    PostgresDeliveryRepository(database_url).publish_ready_generation(
        tenant_id=TENANT_ID,
        document_id=retained.document_id,
        document_version_id=retained.document_version_id,
        lexical_generation_id=generation.id,
    )
    candidates = BM25SearchService(
        PostgresPublicationRepository(database_url), backend
    ).search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="canonical evidence citation",
    )
    assert len(candidates) == 1
    assembler = EvidenceResponseAssembler(PostgresEvidenceRepository(database_url))
    first = assembler.assemble(
        query="canonical evidence citation",
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        candidates=candidates,
        request_id="evidence-integration",
    )
    retry = assembler.assemble(
        query="canonical evidence citation",
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        candidates=candidates,
        request_id="evidence-integration-retry",
    )
    assert len(first.results) == 1
    assert first.results[0].citation_ids
    assert [item.evidence_ids for item in first.citations] == [
        item.evidence_ids for item in retry.citations
    ]
    assert len(first.source_files) == 1
    assert first.source_files[0].id == retained.source_file_id
    assert first.source_files[0].filename == "citation.txt"
    assert search_response_to_wire(first)["query"] == "canonical evidence citation"
    assert store.get_immutable(
        key=retained.object_key,
        checksum_sha256=retained.checksum_sha256,
    ) == source_content
    try:
        assembler.assemble(
            query="canonical evidence citation",
            tenant_id=UUID("10000000-0000-0000-0000-000000001999"),
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            candidates=candidates,
        )
    except KnowledgeBaseAccessError:
        pass
    else:
        raise AssertionError("Cross-tenant evidence materialization was accepted")

    with psycopg.connect(database_url) as connection:
        counts = connection.execute(
            """
            select
              (select count(*) from evidence),
              (select count(*) from evidence_spans),
              (select count(*) from evidence e
               join canonical_documents c on c.id = e.canonical_document_id
               join document_versions v on v.id = c.document_version_id
               join source_files s on s.document_version_id = v.id)
            """
        ).fetchone()
    assert counts[0] == len(first.citations)
    assert counts[1] >= counts[0]
    assert counts[2] == counts[0]
    print("Evidence and citation integration check passed.")


if __name__ == "__main__":
    main()
