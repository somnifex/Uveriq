from __future__ import annotations

from uuid import UUID

import psycopg

from pi_rag.ingestion import (
    CanonicalizationJobRunner,
    CanonicalizationService,
    JobStatus,
    KnowledgeBaseAccessError,
    MarkdownParser,
    ParserRegistry,
    PlainTextParser,
    RetainSourceCommand,
    SourceRetentionService,
)
from pi_rag.ingestion.canonical_postgres import PostgresCanonicalRepository
from pi_rag.ingestion.integration_check import create_bucket, require_environment
from pi_rag.ingestion.job_postgres import PostgresJobRepository
from pi_rag.ingestion.postgres import PostgresSourceIngestionRepository
from pi_rag.storage import S3ObjectStore

TENANT_ID = UUID("10000000-0000-0000-0000-000000000501")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000000501")


class FailOnceCanonicalizer:
    def __init__(self, canonicalizer: CanonicalizationService) -> None:
        self._canonicalizer = canonicalizer
        self._failed = False

    def canonicalize(self, *, tenant_id: UUID, source_file_id: UUID):
        if not self._failed:
            self._failed = True
            raise TimeoutError("synthetic temporary failure")
        return self._canonicalizer.canonicalize(
            tenant_id=tenant_id,
            source_file_id=source_file_id,
        )


def _command(external_key: str, filename: str, media_type: str, content: bytes) -> RetainSourceCommand:
    return RetainSourceCommand(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        external_key=external_key,
        title=external_key,
        original_filename=filename,
        media_type=media_type,
        content=content,
    )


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
            values (%s, %s, 'job-integration', 'Job Integration')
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
    valid = retention.retain(
        _command("retry-source", "retry.txt", "text/plain", b"Canonical after retry.")
    )
    invalid = retention.retain(
        _command("invalid-source", "invalid.md", "text/markdown", b"```\nnot closed")
    )
    lease_source = retention.retain(
        _command("lease-source", "lease.txt", "text/plain", b"Lease recovery.")
    )
    canonicalizer = CanonicalizationService(
        store,
        PostgresCanonicalRepository(database_url),
        ParserRegistry((PlainTextParser(), MarkdownParser())),
    )
    jobs = PostgresJobRepository(database_url)

    retry_runner = CanonicalizationJobRunner(jobs, FailOnceCanonicalizer(canonicalizer))
    first = retry_runner.run(tenant_id=TENANT_ID, source_file_id=valid.source_file_id)
    second = retry_runner.run(tenant_id=TENANT_ID, source_file_id=valid.source_file_id)
    third = retry_runner.run(tenant_id=TENANT_ID, source_file_id=valid.source_file_id)
    assert first.status == JobStatus.RETRYABLE
    assert second.status == JobStatus.SUCCEEDED
    assert third.id == first.id and third.attempt_count == 2
    assert second.output_canonical_document_id is not None

    invalid_runner = CanonicalizationJobRunner(jobs, canonicalizer)
    failed = invalid_runner.run(tenant_id=TENANT_ID, source_file_id=invalid.source_file_id)
    failed_retry = invalid_runner.run(tenant_id=TENANT_ID, source_file_id=invalid.source_file_id)
    assert failed.status == JobStatus.FAILED
    assert failed.last_error_code == "invalid_source"
    assert failed_retry.attempt_count == 1

    lease_job = jobs.ensure(
        tenant_id=TENANT_ID,
        source_file_id=lease_source.source_file_id,
        stage="canonicalize",
        processor_name="lease-check",
        processor_version="1",
        max_attempts=3,
    )
    claimed = jobs.claim(lease_job.id, lease_seconds=300)
    assert claimed is not None and claimed.attempt_count == 1
    assert jobs.claim(lease_job.id, lease_seconds=300) is None
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "update ingestion_jobs set lease_expires_at = now() - interval '1 second' where id = %s",
            (lease_job.id,),
        )
    reclaimed = jobs.claim(lease_job.id, lease_seconds=300)
    assert reclaimed is not None and reclaimed.attempt_count == 2
    jobs.fail(reclaimed.id, error_code="lease_check_complete", retryable=False)

    try:
        invalid_runner.run(
            tenant_id=UUID("10000000-0000-0000-0000-000000000999"),
            source_file_id=valid.source_file_id,
        )
    except KnowledgeBaseAccessError:
        pass
    else:
        raise AssertionError("Cross-tenant ingestion job was accepted")

    with psycopg.connect(database_url) as connection:
        counts = connection.execute(
            """
            select
              count(*),
              count(*) filter (where status = 'succeeded'),
              count(*) filter (where status = 'failed'),
              count(*) filter (where last_error_code is not null)
            from ingestion_jobs
            """
        ).fetchone()
        canonical_count = connection.execute("select count(*) from canonical_documents").fetchone()[0]
    assert counts == (3, 1, 2, 2)
    assert canonical_count == 1

    print("Ingestion job integration check passed.")


if __name__ == "__main__":
    main()
