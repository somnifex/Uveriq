from __future__ import annotations

from uuid import UUID, uuid4

import psycopg

from uveriq.delivery import DeliveryDocument, SourceDownload
from uveriq.ingestion import IngestionJob, JobStatus, KnowledgeBaseAccessError


class PostgresDeliveryRepository:
    _job_columns = """
        j.id, j.source_file_id, j.stage, j.processor_name, j.processor_version,
        j.status, j.attempt_count, j.max_attempts, j.next_attempt_at,
        j.lease_expires_at, j.started_at, j.finished_at, j.last_error_code,
        j.output_canonical_document_id, j.created_at, j.updated_at
    """
    _document_columns = """
        d.id, v.id, s.id, d.external_key, d.title, v.version_number,
        s.original_filename, s.media_type, s.byte_size, v.status,
        j.id, j.status, p.id, v.created_at
    """

    def __init__(self, database_url: str, *, max_attempts: int = 3) -> None:
        self._database_url = database_url
        self._max_attempts = max_attempts

    @staticmethod
    def _job(row: tuple[object, ...]) -> IngestionJob:
        values = list(row)
        values[5] = JobStatus(values[5])
        return IngestionJob(*values)

    @staticmethod
    def _document(row: tuple[object, ...]) -> DeliveryDocument:
        return DeliveryDocument(*row)

    def ensure_job(self, *, tenant_id: UUID, source_file_id: UUID) -> IngestionJob:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                f"""
                insert into ingestion_jobs
                    (id, source_file_id, stage, processor_name, processor_version, max_attempts)
                select %s, s.id, 'deliver', 'pi-document-delivery', '1', %s
                from source_files s
                join document_versions v on v.id = s.document_version_id
                join documents d on d.id = v.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                where s.id = %s and k.tenant_id = %s
                on conflict (source_file_id, stage, processor_name, processor_version)
                do update set updated_at = ingestion_jobs.updated_at
                returning {self._job_columns.replace('j.', '')}
                """,
                (uuid4(), self._max_attempts, source_file_id, tenant_id),
            ).fetchone()
        if row is None:
            raise KnowledgeBaseAccessError("Source file is unavailable.")
        return self._job(row)

    def claim_job(self, job_id: UUID, *, lease_seconds: int) -> IngestionJob | None:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                f"""
                update ingestion_jobs j
                set status = 'running', attempt_count = attempt_count + 1,
                    started_at = now(), finished_at = null,
                    lease_expires_at = now() + make_interval(secs => %s),
                    next_attempt_at = null, last_error_code = null, updated_at = now()
                where id = %s and attempt_count < max_attempts
                  and ((status in ('queued', 'retryable') and coalesce(next_attempt_at, now()) <= now())
                       or (status = 'running' and lease_expires_at <= now()))
                returning {self._job_columns}
                """,
                (lease_seconds, job_id),
            ).fetchone()
        return None if row is None else self._job(row)

    def get_job(self, *, tenant_id: UUID, job_id: UUID) -> IngestionJob:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                f"""
                select {self._job_columns}
                from ingestion_jobs j
                join source_files s on s.id = j.source_file_id
                join document_versions v on v.id = s.document_version_id
                join documents d on d.id = v.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                where j.id = %s and k.tenant_id = %s
                """,
                (job_id, tenant_id),
            ).fetchone()
        if row is None:
            raise KnowledgeBaseAccessError("Ingestion job is unavailable.")
        return self._job(row)

    def mark_processing(self, *, tenant_id: UUID, document_version_id: UUID) -> None:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                """
                update document_versions v set status = 'processing'
                from documents d join knowledge_bases k on k.id = d.knowledge_base_id
                where v.id = %s and d.id = v.document_id and k.tenant_id = %s
                returning v.id
                """,
                (document_version_id, tenant_id),
            ).fetchone()
        if row is None:
            raise KnowledgeBaseAccessError("Document version is unavailable.")

    def complete(
        self,
        *,
        job_id: UUID,
        document_version_id: UUID,
        canonical_document_id: UUID,
        lexical_generation_id: UUID,
        vector_generation_id: UUID | None = None,
    ) -> IngestionJob:
        with psycopg.connect(self._database_url) as connection:
            publication_target = connection.execute(
                """
                select d.id
                from index_generations g
                join document_versions v on v.id = g.document_version_id
                join documents d on d.id = v.document_id
                join source_files s on s.document_version_id = v.id
                join ingestion_jobs j on j.source_file_id = s.id
                where g.id = %s and g.status = 'ready'
                  and g.backend = 'opensearch-bm25'
                  and v.id = %s and v.status = 'processing'
                  and j.id = %s and j.status = 'running'
                for update of d
                """,
                (lexical_generation_id, document_version_id, job_id),
            ).fetchone()
            if publication_target is None:
                raise RuntimeError("Only a ready generation for the running version can publish")
            if vector_generation_id is not None:
                vector_target = connection.execute(
                    """
                    select 1
                    from index_generations g
                    where g.id = %s and g.status = 'ready'
                      and g.backend like 'opensearch-vector:%%'
                      and g.document_version_id = %s
                    for update of g
                    """,
                    (vector_generation_id, document_version_id),
                ).fetchone()
                if vector_target is None:
                    raise RuntimeError("Only a ready vector generation for the running version can publish")
            row = connection.execute(
                f"""
                update ingestion_jobs j
                set status = 'succeeded', output_canonical_document_id = %s,
                    lease_expires_at = null, finished_at = now(), updated_at = now()
                where j.id = %s and j.status = 'running'
                returning {self._job_columns}
                """,
                (canonical_document_id, job_id),
            ).fetchone()
            if row is None:
                raise RuntimeError("Only a running delivery job can succeed")
            updated = connection.execute(
                "update document_versions set status = 'ready' where id = %s and status = 'processing' returning id",
                (document_version_id,),
            ).fetchone()
            if updated is None:
                raise RuntimeError("Only a processing document version can become ready")
            self._write_publication(
                connection,
                document_id=publication_target[0],
                document_version_id=document_version_id,
                lexical_generation_id=lexical_generation_id,
                vector_generation_id=vector_generation_id,
                action="publish",
            )
        return self._job(row)

    @staticmethod
    def _write_publication(
        connection: psycopg.Connection[object],
        *,
        document_id: UUID,
        document_version_id: UUID,
        lexical_generation_id: UUID,
        vector_generation_id: UUID | None,
        action: str,
    ) -> None:
        current = connection.execute(
            "select revision from document_publications where document_id = %s for update",
            (document_id,),
        ).fetchone()
        revision = 1 if current is None else current[0] + 1
        connection.execute(
            """
            insert into document_publications
                (document_id, document_version_id, lexical_generation_id,
                 vector_generation_id, revision)
            values (%s, %s, %s, %s, %s)
            on conflict (document_id) do update set
                document_version_id = excluded.document_version_id,
                lexical_generation_id = excluded.lexical_generation_id,
                vector_generation_id = excluded.vector_generation_id,
                revision = excluded.revision,
                updated_at = now()
            """,
            (document_id, document_version_id, lexical_generation_id, vector_generation_id, revision),
        )
        connection.execute(
            """
            insert into document_publication_history
                (id, document_id, revision, document_version_id,
                 lexical_generation_id, vector_generation_id, action)
            values (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                uuid4(),
                document_id,
                revision,
                document_version_id,
                lexical_generation_id,
                vector_generation_id,
                action,
            ),
        )

    def publish_ready_generation(
        self,
        *,
        tenant_id: UUID,
        document_id: UUID,
        document_version_id: UUID,
        lexical_generation_id: UUID,
        vector_generation_id: UUID | None = None,
        action: str = "publish",
    ) -> None:
        if action not in {"publish", "rollback"}:
            raise ValueError("Publication action is invalid")
        with psycopg.connect(self._database_url) as connection:
            target = connection.execute(
                """
                select d.id
                from documents d
                join knowledge_bases k on k.id = d.knowledge_base_id
                join document_versions v on v.document_id = d.id
                join index_generations g on g.document_version_id = v.id
                where d.id = %s and k.tenant_id = %s
                  and v.id = %s and v.status = 'ready'
                  and g.id = %s and g.status = 'ready'
                  and g.backend = 'opensearch-bm25'
                for update of d
                """,
                (document_id, tenant_id, document_version_id, lexical_generation_id),
            ).fetchone()
            if target is None:
                raise KnowledgeBaseAccessError("Ready publication target is unavailable.")
            if vector_generation_id is not None:
                vector_target = connection.execute(
                    """
                    select 1
                    from index_generations g
                    where g.id = %s and g.status = 'ready'
                      and g.backend like 'opensearch-vector:%%'
                      and g.document_version_id = %s
                    for update of g
                    """,
                    (vector_generation_id, document_version_id),
                ).fetchone()
                if vector_target is None:
                    raise KnowledgeBaseAccessError("Ready vector publication target is unavailable.")
            self._write_publication(
                connection,
                document_id=document_id,
                document_version_id=document_version_id,
                lexical_generation_id=lexical_generation_id,
                vector_generation_id=vector_generation_id,
                action=action,
            )

    def rollback_publication(
        self,
        *,
        tenant_id: UUID,
        document_id: UUID,
        document_version_id: UUID,
        lexical_generation_id: UUID,
        vector_generation_id: UUID | None = None,
    ) -> None:
        self.publish_ready_generation(
            tenant_id=tenant_id,
            document_id=document_id,
            document_version_id=document_version_id,
            lexical_generation_id=lexical_generation_id,
            vector_generation_id=vector_generation_id,
            action="rollback",
        )

    def fail(
        self,
        *,
        job_id: UUID,
        document_version_id: UUID,
        error_code: str,
        retryable: bool,
    ) -> IngestionJob:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                f"""
                update ingestion_jobs j
                set status = case when %s and attempt_count < max_attempts then 'retryable' else 'failed' end,
                    next_attempt_at = case when %s and attempt_count < max_attempts then now() else null end,
                    lease_expires_at = null,
                    finished_at = case when %s and attempt_count < max_attempts then null else now() end,
                    last_error_code = %s, updated_at = now()
                where j.id = %s and j.status = 'running'
                returning {self._job_columns}
                """,
                (retryable, retryable, retryable, error_code, job_id),
            ).fetchone()
            if row is None:
                raise RuntimeError("Only a running delivery job can fail")
            job = self._job(row)
            if job.status == JobStatus.FAILED:
                connection.execute(
                    "update document_versions set status = 'failed' where id = %s",
                    (document_version_id,),
                )
        return job

    def document_for_version(
        self, *, tenant_id: UUID, document_version_id: UUID
    ) -> DeliveryDocument:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                f"""
                select {self._document_columns}
                from document_versions v
                join documents d on d.id = v.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                join source_files s on s.document_version_id = v.id
                left join lateral (
                    select id, status, output_canonical_document_id
                    from ingestion_jobs where source_file_id = s.id and stage = 'deliver'
                    order by created_at desc limit 1
                ) j on true
                left join lateral (
                    select id from chunk_projections
                    where canonical_document_id = j.output_canonical_document_id and status = 'ready'
                    order by created_at desc limit 1
                ) p on true
                where v.id = %s and k.tenant_id = %s
                """,
                (document_version_id, tenant_id),
            ).fetchone()
        if row is None:
            raise KnowledgeBaseAccessError("Document version is unavailable.")
        return self._document(row)

    def list_documents(
        self, *, tenant_id: UUID, knowledge_base_id: UUID
    ) -> tuple[DeliveryDocument, ...]:
        with psycopg.connect(self._database_url) as connection:
            authorized = connection.execute(
                "select 1 from knowledge_bases where id = %s and tenant_id = %s",
                (knowledge_base_id, tenant_id),
            ).fetchone()
            if authorized is None:
                raise KnowledgeBaseAccessError("Knowledge base is unavailable.")
            rows = connection.execute(
                f"""
                select {self._document_columns}
                from documents d
                join lateral (
                    select * from document_versions where document_id = d.id
                    order by version_number desc limit 1
                ) v on true
                join source_files s on s.document_version_id = v.id
                left join lateral (
                    select id, status, output_canonical_document_id
                    from ingestion_jobs where source_file_id = s.id and stage = 'deliver'
                    order by created_at desc limit 1
                ) j on true
                left join lateral (
                    select id from chunk_projections
                    where canonical_document_id = j.output_canonical_document_id and status = 'ready'
                    order by created_at desc limit 1
                ) p on true
                where d.knowledge_base_id = %s
                order by v.created_at desc, d.id
                """,
                (knowledge_base_id,),
            ).fetchall()
        return tuple(self._document(row) for row in rows)

    def source_for_download(self, *, tenant_id: UUID, source_file_id: UUID) -> SourceDownload:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                """
                select s.id, s.object_key, s.original_filename, s.media_type,
                       s.byte_size, s.checksum_sha256
                from source_files s
                join document_versions v on v.id = s.document_version_id
                join documents d on d.id = v.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                where s.id = %s and k.tenant_id = %s
                """,
                (source_file_id, tenant_id),
            ).fetchone()
        if row is None:
            raise KnowledgeBaseAccessError("Source file is unavailable.")
        return SourceDownload(*row)
