from __future__ import annotations

from uuid import UUID, uuid4

import psycopg

from uveriq.ingestion.source_retention import (
    IngestionIntegrityError,
    KnowledgeBaseAccessError,
    RetainedSource,
)


class PostgresSourceIngestionRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def authorize(self, *, tenant_id: UUID, knowledge_base_id: UUID) -> None:
        with psycopg.connect(self._database_url) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "select 1 from knowledge_bases where id = %s and tenant_id = %s",
                    (knowledge_base_id, tenant_id),
                )
                if cursor.fetchone() is None:
                    raise KnowledgeBaseAccessError("Knowledge base is unavailable.")

    def retain(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        external_key: str,
        title: str,
        original_filename: str,
        media_type: str,
        byte_size: int,
        object_key: str,
        checksum_sha256: str,
    ) -> RetainedSource:
        with psycopg.connect(self._database_url) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    "select 1 from knowledge_bases where id = %s and tenant_id = %s",
                    (knowledge_base_id, tenant_id),
                )
                if cursor.fetchone() is None:
                    raise KnowledgeBaseAccessError("Knowledge base is unavailable.")

                document_id = uuid4()
                cursor.execute(
                    """
                    insert into documents (id, knowledge_base_id, external_key, title)
                    values (%s, %s, %s, %s)
                    on conflict (knowledge_base_id, external_key)
                    do update set external_key = excluded.external_key
                    returning id
                    """,
                    (document_id, knowledge_base_id, external_key, title),
                )
                document_id = cursor.fetchone()[0]
                cursor.execute(
                    "select id from documents where id = %s for update",
                    (document_id,),
                )

                cursor.execute(
                    """
                    select v.id, v.version_number, s.id, s.object_key, s.checksum_sha256
                    from document_versions v
                    left join source_files s on s.document_version_id = v.id
                    where v.document_id = %s and v.source_checksum_sha256 = %s
                    """,
                    (document_id, checksum_sha256),
                )
                existing = cursor.fetchone()
                if existing is not None:
                    version_id, version_number, source_id, stored_key, stored_checksum = existing
                    if source_id is None or stored_key != object_key or stored_checksum != checksum_sha256:
                        raise IngestionIntegrityError("Existing source metadata is incomplete or inconsistent.")
                    return RetainedSource(
                        document_id=document_id,
                        document_version_id=version_id,
                        source_file_id=source_id,
                        version_number=version_number,
                        object_key=stored_key,
                        checksum_sha256=stored_checksum,
                        created=False,
                    )

                cursor.execute(
                    "select coalesce(max(version_number), 0) + 1 from document_versions where document_id = %s",
                    (document_id,),
                )
                version_number = cursor.fetchone()[0]
                version_id = uuid4()
                source_id = uuid4()
                cursor.execute(
                    """
                    insert into document_versions
                        (id, document_id, version_number, source_checksum_sha256)
                    values (%s, %s, %s, %s)
                    """,
                    (version_id, document_id, version_number, checksum_sha256),
                )
                cursor.execute(
                    """
                    insert into source_files
                        (id, document_version_id, object_key, original_filename, media_type, byte_size, checksum_sha256)
                    values (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        source_id,
                        version_id,
                        object_key,
                        original_filename,
                        media_type,
                        byte_size,
                        checksum_sha256,
                    ),
                )
                return RetainedSource(
                    document_id=document_id,
                    document_version_id=version_id,
                    source_file_id=source_id,
                    version_number=version_number,
                    object_key=object_key,
                    checksum_sha256=checksum_sha256,
                    created=True,
                )
