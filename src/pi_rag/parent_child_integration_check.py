from __future__ import annotations

from uuid import UUID

import psycopg

from pi_rag.chunk_preview import ChunkPreviewService
from pi_rag.chunk_preview_postgres import PostgresChunkPreviewRepository
from pi_rag.chunking import ParentChildChunker, ProjectionService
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

TENANT_ID = UUID("10000000-0000-0000-0000-000000000801")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000000801")


def main() -> None:
    database_url = require_environment("DATABASE_URL")
    endpoint = require_environment("OBJECT_STORAGE_ENDPOINT")
    access_key = require_environment("OBJECT_STORAGE_ACCESS_KEY")
    secret_key = require_environment("OBJECT_STORAGE_SECRET_KEY")
    bucket = require_environment("OBJECT_STORAGE_BUCKET")
    create_bucket(endpoint, access_key, secret_key, bucket)
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "insert into knowledge_bases (id, tenant_id, slug, name) values (%s, %s, 'parent-child', 'Parent Child')",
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
            "hierarchy-source",
            "Hierarchy Source",
            "hierarchy.txt",
            "text/plain",
            b"one two three four\n\nfive six seven eight",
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
            "parent-child",
            ChunkingStrategy.PARENT_CHILD,
            {"parent_max_tokens": 5, "child_max_tokens": 3, "child_overlap_tokens": 1},
        )
    )
    projections = ProjectionService(PostgresProjectionRepository(database_url), ParentChildChunker())
    first = projections.project(
        tenant_id=TENANT_ID,
        canonical_document_id=canonical.canonical_document_id,
        ingestion_profile_id=profile.id,
    )
    retry = projections.project(
        tenant_id=TENANT_ID,
        canonical_document_id=canonical.canonical_document_id,
        ingestion_profile_id=profile.id,
    )
    assert first.created and not retry.created and first.projection_id == retry.projection_id
    assert first.chunk_count == 5

    preview_service = ChunkPreviewService(PostgresChunkPreviewRepository(database_url))
    preview = preview_service.read(tenant_id=TENANT_ID, projection_id=first.projection_id)
    parents = [chunk for chunk in preview.chunks if chunk.kind == "parent"]
    children = [chunk for chunk in preview.chunks if chunk.kind == "child"]
    assert len(parents) == 2 and len(children) == 3
    parent_ids = {parent.id for parent in parents}
    assert all(child.parent_chunk_id in parent_ids for child in children)
    assert all(span.source_location for chunk in preview.chunks for span in chunk.spans)
    try:
        preview_service.read(
            tenant_id=UUID("10000000-0000-0000-0000-000000000999"),
            projection_id=first.projection_id,
        )
    except KnowledgeBaseAccessError:
        pass
    else:
        raise AssertionError("Cross-tenant preview was accepted")

    with psycopg.connect(database_url) as connection:
        invalid_links = connection.execute(
            """
            select count(*) from chunks child
            join chunks parent on parent.id = child.parent_chunk_id
            where child.chunk_projection_id <> parent.chunk_projection_id
               or child.kind <> 'child' or parent.kind <> 'parent'
            """
        ).fetchone()[0]
        reconstruction = connection.execute(
            """
            select c.content,
                   string_agg(substring(n.content from s.start_char + 1 for s.end_char - s.start_char), E'\n' order by s.ordinal)
            from chunks c join chunk_spans s on s.chunk_id = c.id
            join document_nodes n on n.id = s.document_node_id
            where c.chunk_projection_id = %s
            group by c.id, c.ordinal, c.content order by c.ordinal
            """,
            (first.projection_id,),
        ).fetchall()
    assert invalid_links == 0
    assert all(content == rebuilt for content, rebuilt in reconstruction)
    print("Parent-child projection and preview integration check passed.")


if __name__ == "__main__":
    main()
