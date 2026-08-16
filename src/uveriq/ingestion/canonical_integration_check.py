from __future__ import annotations

from uuid import UUID

import psycopg

from uveriq.ingestion import (
    CanonicalizationService,
    KnowledgeBaseAccessError,
    MarkdownParser,
    ParserRegistry,
    PlainTextParser,
    RetainSourceCommand,
    SourceRetentionService,
)
from uveriq.ingestion.canonical_postgres import PostgresCanonicalRepository
from uveriq.ingestion.integration_check import create_bucket, require_environment
from uveriq.ingestion.postgres import PostgresSourceIngestionRepository
from uveriq.storage import S3ObjectStore

TENANT_ID = UUID("10000000-0000-0000-0000-000000000201")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000000201")


def main() -> None:
    database_url = require_environment("DATABASE_URL")
    endpoint = require_environment("OBJECT_STORAGE_ENDPOINT")
    access_key = require_environment("OBJECT_STORAGE_ACCESS_KEY")
    secret_key = require_environment("OBJECT_STORAGE_SECRET_KEY")
    bucket = require_environment("OBJECT_STORAGE_BUCKET")
    create_bucket(endpoint, access_key, secret_key, bucket)

    with psycopg.connect(database_url) as connection:
        connection.execute(
            """
            insert into knowledge_bases (id, tenant_id, slug, name)
            values (%s, %s, 'canonical-integration', 'Canonical Integration')
            on conflict do nothing
            """,
            (KNOWLEDGE_BASE_ID, TENANT_ID),
        )

    store = S3ObjectStore(
        endpoint_url=endpoint,
        access_key=access_key,
        secret_key=secret_key,
        bucket=bucket,
    )
    retention = SourceRetentionService(store, PostgresSourceIngestionRepository(database_url))
    retained = retention.retain(
        RetainSourceCommand(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            external_key="canonical-policy",
            title="Canonical Policy",
            original_filename="policy.md",
            media_type="text/markdown",
            content=b"# Policy\n\nRetain every source.\n\n```text\nimmutable\n```\n",
        )
    )

    canonicalization = CanonicalizationService(
        store,
        PostgresCanonicalRepository(database_url),
        ParserRegistry((PlainTextParser(), MarkdownParser())),
    )
    first = canonicalization.canonicalize(
        tenant_id=TENANT_ID,
        source_file_id=retained.source_file_id,
    )
    retry = canonicalization.canonicalize(
        tenant_id=TENANT_ID,
        source_file_id=retained.source_file_id,
    )

    assert first.created is True
    assert retry.created is False
    assert first.canonical_document_id == retry.canonical_document_id
    assert first.node_count == 3

    try:
        canonicalization.canonicalize(
            tenant_id=UUID("10000000-0000-0000-0000-000000000999"),
            source_file_id=retained.source_file_id,
        )
    except KnowledgeBaseAccessError:
        pass
    else:
        raise AssertionError("Cross-tenant canonicalization was accepted")

    with psycopg.connect(database_url) as connection:
        canonical_count = connection.execute(
            "select count(*) from canonical_documents where document_version_id = %s",
            (retained.document_version_id,),
        ).fetchone()[0]
        nodes = connection.execute(
            """
            select ordinal, kind, content, source_location
            from document_nodes
            where canonical_document_id = %s
            order by ordinal
            """,
            (first.canonical_document_id,),
        ).fetchall()
    assert canonical_count == 1
    assert [row[1] for row in nodes] == ["heading", "paragraph", "code"]
    assert nodes[0][2] == "Policy"
    assert nodes[0][3] == {"line_start": 1, "line_end": 1, "level": 1}
    assert nodes[2][2] == "immutable"

    print("Canonicalization integration check passed.")


if __name__ == "__main__":
    main()
