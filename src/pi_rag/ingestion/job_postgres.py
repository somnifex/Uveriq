from __future__ import annotations

from uuid import UUID, uuid4

import psycopg

from pi_rag.ingestion.jobs import IngestionJob, JobStatus
from pi_rag.ingestion.source_retention import KnowledgeBaseAccessError


class PostgresJobRepository:
    _columns = """
        id, source_file_id, stage, processor_name, processor_version, status,
        attempt_count, max_attempts, next_attempt_at, lease_expires_at,
        started_at, finished_at, last_error_code, output_canonical_document_id,
        created_at, updated_at
    """

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    @staticmethod
    def _job(row: tuple[object, ...]) -> IngestionJob:
        values = list(row)
        values[5] = JobStatus(values[5])
        return IngestionJob(*values)

    def ensure(
        self,
        *,
        tenant_id: UUID,
        source_file_id: UUID,
        stage: str,
        processor_name: str,
        processor_version: str,
        max_attempts: int,
    ) -> IngestionJob:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                f"""
                insert into ingestion_jobs
                    (id, source_file_id, stage, processor_name, processor_version, max_attempts)
                select %s, s.id, %s, %s, %s, %s
                from source_files s
                join document_versions v on v.id = s.document_version_id
                join documents d on d.id = v.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                where s.id = %s and k.tenant_id = %s
                on conflict (source_file_id, stage, processor_name, processor_version)
                do update set updated_at = ingestion_jobs.updated_at
                returning {self._columns}
                """,
                (
                    uuid4(),
                    stage,
                    processor_name,
                    processor_version,
                    max_attempts,
                    source_file_id,
                    tenant_id,
                ),
            ).fetchone()
        if row is None:
            raise KnowledgeBaseAccessError("Source file is unavailable.")
        return self._job(row)

    def claim(self, job_id: UUID, *, lease_seconds: int) -> IngestionJob | None:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                f"""
                update ingestion_jobs
                set status = 'running',
                    attempt_count = attempt_count + 1,
                    started_at = now(),
                    finished_at = null,
                    lease_expires_at = now() + make_interval(secs => %s),
                    next_attempt_at = null,
                    last_error_code = null,
                    updated_at = now()
                where id = %s
                  and attempt_count < max_attempts
                  and (
                    (status in ('queued', 'retryable') and coalesce(next_attempt_at, now()) <= now())
                    or (status = 'running' and lease_expires_at <= now())
                  )
                returning {self._columns}
                """,
                (lease_seconds, job_id),
            ).fetchone()
        return None if row is None else self._job(row)

    def get(self, job_id: UUID) -> IngestionJob:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                f"select {self._columns} from ingestion_jobs where id = %s",
                (job_id,),
            ).fetchone()
        if row is None:
            raise LookupError("Ingestion job is unavailable")
        return self._job(row)

    def succeed(self, job_id: UUID, output_id: UUID) -> IngestionJob:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                f"""
                update ingestion_jobs
                set status = 'succeeded', output_canonical_document_id = %s,
                    lease_expires_at = null, finished_at = now(), updated_at = now()
                where id = %s and status = 'running'
                returning {self._columns}
                """,
                (output_id, job_id),
            ).fetchone()
        if row is None:
            raise RuntimeError("Only a running job can succeed")
        return self._job(row)

    def fail(self, job_id: UUID, *, error_code: str, retryable: bool) -> IngestionJob:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                f"""
                update ingestion_jobs
                set status = case
                      when %s and attempt_count < max_attempts then 'retryable'
                      else 'failed'
                    end,
                    next_attempt_at = case
                      when %s and attempt_count < max_attempts then now()
                      else null
                    end,
                    lease_expires_at = null,
                    finished_at = case
                      when %s and attempt_count < max_attempts then null
                      else now()
                    end,
                    last_error_code = %s,
                    updated_at = now()
                where id = %s and status = 'running'
                returning {self._columns}
                """,
                (retryable, retryable, retryable, error_code, job_id),
            ).fetchone()
        if row is None:
            raise RuntimeError("Only a running job can fail")
        return self._job(row)
