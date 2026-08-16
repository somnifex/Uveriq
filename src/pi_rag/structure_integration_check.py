from __future__ import annotations

from uuid import UUID

import psycopg

from pi_rag.chunking import ProjectionService, StructureAwareChunker
from pi_rag.chunking_postgres import PostgresProjectionRepository
from pi_rag.domain import ChunkingStrategy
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
from pi_rag.profiles import ProfileService, ProfileSpec
from pi_rag.profiles_postgres import PostgresProfileRepository
from pi_rag.storage import S3ObjectStore

TENANT_ID = UUID("10000000-0000-0000-0000-000000000701")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000000701")


def main() -> None:
    database_url = require_environment("DATABASE_URL")
    endpoint = require_environment("OBJECT_STORAGE_ENDPOINT")
    access_key = require_environment("OBJECT_STORAGE_ACCESS_KEY")
    secret_key = require_environment("OBJECT_STORAGE_SECRET_KEY")
    bucket = require_environment("OBJECT_STORAGE_BUCKET")
    create_bucket(endpoint, access_key, secret_key, bucket)
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "insert into knowledge_bases (id, tenant_id, slug, name) values (%s, %s, 'structure', 'Structure')",
            (KNOWLEDGE_BASE_ID, TENANT_ID),
        )

    profiles = ProfileService(PostgresProfileRepository(database_url))
    spec = ProfileSpec(
        TENANT_ID,
        KNOWLEDGE_BASE_ID,
        "default",
        ChunkingStrategy.STRUCTURE_AWARE,
        {"max_tokens": 4},
    )
    first_profile = profiles.create(spec)
    retry_profile = profiles.create(spec)
    changed_profile = profiles.create(
        ProfileSpec(
            TENANT_ID,
            KNOWLEDGE_BASE_ID,
            "default",
            ChunkingStrategy.STRUCTURE_AWARE,
            {"max_tokens": 5},
        )
    )
    assert first_profile.created and not retry_profile.created
    assert first_profile.id == retry_profile.id
    assert (first_profile.version, changed_profile.version) == (1, 2)
    try:
        profiles.create(
            ProfileSpec(
                UUID("10000000-0000-0000-0000-000000000999"),
                KNOWLEDGE_BASE_ID,
                "unauthorized",
                ChunkingStrategy.STRUCTURE_AWARE,
                {"max_tokens": 4},
            )
        )
    except KnowledgeBaseAccessError:
        pass
    else:
        raise AssertionError("Cross-tenant profile was accepted")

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
            "structure-source",
            "Structure Source",
            "structure.txt",
            "text/plain",
            b"heading one\n\nshort paragraph\n\none two three four five six",
        )
    )
    canonical = CanonicalizationService(
        store,
        PostgresCanonicalRepository(database_url),
        ParserRegistry((PlainTextParser(),)),
    ).canonicalize(tenant_id=TENANT_ID, source_file_id=retained.source_file_id)
    projection_service = ProjectionService(
        PostgresProjectionRepository(database_url),
        StructureAwareChunker(),
    )
    first = projection_service.project(
        tenant_id=TENANT_ID,
        canonical_document_id=canonical.canonical_document_id,
        ingestion_profile_id=first_profile.id,
    )
    retry = projection_service.project(
        tenant_id=TENANT_ID,
        canonical_document_id=canonical.canonical_document_id,
        ingestion_profile_id=first_profile.id,
    )
    assert first.created and not retry.created and first.projection_id == retry.projection_id
    assert first.chunk_count == 3

    with psycopg.connect(database_url) as connection:
        rows = connection.execute(
            """
            select c.content,
                   string_agg(substring(n.content from s.start_char + 1 for s.end_char - s.start_char), E'\n' order by s.ordinal)
            from chunks c
            join chunk_spans s on s.chunk_id = c.id
            join document_nodes n on n.id = s.document_node_id
            where c.chunk_projection_id = %s
            group by c.id, c.ordinal, c.content order by c.ordinal
            """,
            (first.projection_id,),
        ).fetchall()
        profile_count = connection.execute("select count(*) from ingestion_profiles").fetchone()[0]
    assert all(content == reconstructed for content, reconstructed in rows)
    assert profile_count == 2
    print("Structure-aware profile integration check passed.")


if __name__ == "__main__":
    main()
