from __future__ import annotations

from uuid import UUID

import psycopg

from pi_rag.chunking import ParentChildChunker, ProjectionService
from pi_rag.chunking_postgres import PostgresProjectionRepository
from pi_rag.domain import ChunkingStrategy
from pi_rag.ingestion import (
    CanonicalizationService,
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

TENANT_ID = UUID("10000000-0000-0000-0000-000000001001")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000001001")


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
            "insert into knowledge_bases (id, tenant_id, slug, name) values (%s, %s, 'bm25', 'BM25')",
            (KNOWLEDGE_BASE_ID, TENANT_ID),
        )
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
            "retention-policy",
            "Retention Policy",
            "retention.txt",
            "text/plain",
            b"retain canonical evidence for citations\n\nindexes remain rebuildable projections",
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
            "retrieval",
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
    indexer = LexicalIndexService(PostgresIndexGenerationRepository(database_url), backend)
    first = indexer.index(
        tenant_id=TENANT_ID,
        projection_id=projection.projection_id,
        build_key="bm25-integration-build",
    )
    retry = indexer.index(
        tenant_id=TENANT_ID,
        projection_id=projection.projection_id,
        build_key="bm25-integration-build",
    )
    assert first.id == retry.id
    assert len(first.documents) == 4

    with psycopg.connect(database_url) as connection:
        connection.execute(
            "update document_versions set status = 'ready' where id = %s",
            (retained.document_version_id,),
        )
    PostgresDeliveryRepository(database_url).publish_ready_generation(
        tenant_id=TENANT_ID,
        document_id=retained.document_id,
        document_version_id=retained.document_version_id,
        lexical_generation_id=first.id,
    )
    finder = BM25SearchService(PostgresPublicationRepository(database_url), backend)
    results = finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="canonical evidence",
    )
    assert len(results) == 1
    assert results[0].title == "Retention Policy"
    assert results[0].document_id == retained.document_id
    assert finder.search(
        tenant_id=UUID("10000000-0000-0000-0000-000000001999"),
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="canonical evidence",
    ) == ()
    assert finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=UUID("00000000-0000-0000-0000-000000001999"),
        query="canonical evidence",
    ) == ()

    with psycopg.connect(database_url) as connection:
        generation = connection.execute(
            "select count(*), min(status), min(item_count) from index_generations"
        ).fetchone()
    assert generation == (1, "ready", 4)
    print("OpenSearch BM25 integration check passed.")


if __name__ == "__main__":
    main()
