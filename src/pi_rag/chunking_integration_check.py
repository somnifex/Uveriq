from __future__ import annotations

from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from pi_rag.chunking import FixedTokenChunker, ProjectionService, configuration_sha256
from pi_rag.chunking_postgres import PostgresProjectionRepository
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
from pi_rag.storage import S3ObjectStore

TENANT_ID = UUID("10000000-0000-0000-0000-000000000601")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000000601")
PROFILE_ID = UUID("00000000-0000-0000-0000-000000000602")


def main() -> None:
    database_url = require_environment("DATABASE_URL")
    endpoint = require_environment("OBJECT_STORAGE_ENDPOINT")
    access_key = require_environment("OBJECT_STORAGE_ACCESS_KEY")
    secret_key = require_environment("OBJECT_STORAGE_SECRET_KEY")
    bucket = require_environment("OBJECT_STORAGE_BUCKET")
    create_bucket(endpoint, access_key, secret_key, bucket)
    configuration = {"max_tokens": 3, "overlap_tokens": 1}
    configuration_hash = configuration_sha256(configuration)

    with psycopg.connect(database_url) as connection:
        connection.execute(
            """
            insert into knowledge_bases (id, tenant_id, slug, name)
            values (%s, %s, 'chunking-integration', 'Chunking Integration')
            """,
            (KNOWLEDGE_BASE_ID, TENANT_ID),
        )
        connection.execute(
            """
            insert into ingestion_profiles
                (id, knowledge_base_id, name, version, strategy, configuration, configuration_sha256)
            values (%s, %s, 'fixed fallback', 1, 'fixed-token', %s, %s)
            """,
            (PROFILE_ID, KNOWLEDGE_BASE_ID, Jsonb(configuration), configuration_hash),
        )

    store = S3ObjectStore(
        endpoint_url=endpoint,
        access_key=access_key,
        secret_key=secret_key,
        bucket=bucket,
    )
    retained = SourceRetentionService(
        store,
        PostgresSourceIngestionRepository(database_url),
    ).retain(
        RetainSourceCommand(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            external_key="chunk-source",
            title="Chunk Source",
            original_filename="chunk.txt",
            media_type="text/plain",
            content=b"alpha beta gamma\n\ndelta epsilon zeta",
        )
    )
    canonical = CanonicalizationService(
        store,
        PostgresCanonicalRepository(database_url),
        ParserRegistry((PlainTextParser(),)),
    ).canonicalize(tenant_id=TENANT_ID, source_file_id=retained.source_file_id)
    service = ProjectionService(PostgresProjectionRepository(database_url), FixedTokenChunker())

    first = service.project(
        tenant_id=TENANT_ID,
        canonical_document_id=canonical.canonical_document_id,
        ingestion_profile_id=PROFILE_ID,
    )
    retry = service.project(
        tenant_id=TENANT_ID,
        canonical_document_id=canonical.canonical_document_id,
        ingestion_profile_id=PROFILE_ID,
    )
    assert first.created is True
    assert retry.created is False
    assert first.projection_id == retry.projection_id
    assert first.chunk_count == 3

    try:
        service.project(
            tenant_id=UUID("10000000-0000-0000-0000-000000000999"),
            canonical_document_id=canonical.canonical_document_id,
            ingestion_profile_id=PROFILE_ID,
        )
    except KnowledgeBaseAccessError:
        pass
    else:
        raise AssertionError("Cross-tenant projection was accepted")

    with psycopg.connect(database_url) as connection:
        counts = connection.execute(
            """
            select
              (select count(*) from chunk_projections where id = %s),
              (select count(*) from chunks where chunk_projection_id = %s),
              (select count(*) from chunk_spans s join chunks c on c.id = s.chunk_id
               where c.chunk_projection_id = %s)
            """,
            (first.projection_id, first.projection_id, first.projection_id),
        ).fetchone()
        reconstruction = connection.execute(
            """
            select c.content,
                   string_agg(
                     substring(n.content from s.start_char + 1 for s.end_char - s.start_char),
                     E'\n' order by s.ordinal
                   )
            from chunks c
            join chunk_spans s on s.chunk_id = c.id
            join document_nodes n on n.id = s.document_node_id
            where c.chunk_projection_id = %s
            group by c.id, c.ordinal, c.content
            order by c.ordinal
            """,
            (first.projection_id,),
        ).fetchall()
        status = connection.execute(
            "select status from chunk_projections where id = %s",
            (first.projection_id,),
        ).fetchone()[0]
    assert counts == (1, 3, 4)
    assert all(content == reconstructed for content, reconstructed in reconstruction)
    assert status == "ready"

    print("Fixed-token projection integration check passed.")


if __name__ == "__main__":
    main()
