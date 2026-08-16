from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import UUID

import boto3
import psycopg
from botocore.client import Config
from botocore.exceptions import ClientError

from uveriq.ingestion import (
    KnowledgeBaseAccessError,
    RetainedSource,
    RetainSourceCommand,
    SourceRetentionService,
)
from uveriq.ingestion.postgres import PostgresSourceIngestionRepository
from uveriq.storage import S3ObjectStore

TENANT_ID = UUID("10000000-0000-0000-0000-000000000101")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000000101")


def require_environment(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} is required")
    return value


def create_bucket(endpoint: str, access_key: str, secret_key: str, bucket: str) -> None:
    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}),
    )
    try:
        client.create_bucket(Bucket=bucket)
    except ClientError as error:
        code = str(error.response.get("Error", {}).get("Code", ""))
        if code not in {"BucketAlreadyExists", "BucketAlreadyOwnedByYou"}:
            raise


class SynchronizedPostgresSourceIngestionRepository(PostgresSourceIngestionRepository):
    def __init__(self, database_url: str, barrier: Barrier) -> None:
        super().__init__(database_url)
        self._barrier = barrier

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
        self._barrier.wait(timeout=30)
        return super().retain(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            external_key=external_key,
            title=title,
            original_filename=original_filename,
            media_type=media_type,
            byte_size=byte_size,
            object_key=object_key,
            checksum_sha256=checksum_sha256,
        )


def command(content: bytes, *, external_key: str = "integration-policy") -> RetainSourceCommand:
    return RetainSourceCommand(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        external_key=external_key,
        title="Integration Policy",
        original_filename="policy.txt",
        media_type="text/plain",
        content=content,
    )


def retain_concurrently(
    commands: tuple[RetainSourceCommand, RetainSourceCommand],
    *,
    database_url: str,
    endpoint: str,
    access_key: str,
    secret_key: str,
    bucket: str,
) -> tuple[RetainedSource, RetainedSource]:
    barrier = Barrier(len(commands))

    def retain(value: RetainSourceCommand) -> RetainedSource:
        service = SourceRetentionService(
            S3ObjectStore(
                endpoint_url=endpoint,
                access_key=access_key,
                secret_key=secret_key,
                bucket=bucket,
            ),
            SynchronizedPostgresSourceIngestionRepository(database_url, barrier),
        )
        return service.retain(value)

    with ThreadPoolExecutor(max_workers=len(commands)) as executor:
        futures = tuple(executor.submit(retain, value) for value in commands)
        first, second = (future.result(timeout=60) for future in futures)
        return first, second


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
            values (%s, %s, 'retention-integration', 'Retention Integration')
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
    repository = PostgresSourceIngestionRepository(database_url)
    service = SourceRetentionService(store, repository)

    first = service.retain(command(b"version one"))
    retry = service.retain(command(b"version one"))
    second = service.retain(command(b"version two"))

    assert first.created is True
    assert retry.created is False
    assert first.document_version_id == retry.document_version_id
    assert first.source_file_id == retry.source_file_id
    assert first.document_id == second.document_id
    assert (first.version_number, second.version_number) == (1, 2)

    identical = retain_concurrently(
        (
            command(b"same concurrent content", external_key="concurrent-identical"),
            command(b"same concurrent content", external_key="concurrent-identical"),
        ),
        database_url=database_url,
        endpoint=endpoint,
        access_key=access_key,
        secret_key=secret_key,
        bucket=bucket,
    )
    assert identical[0].document_id == identical[1].document_id
    assert identical[0].document_version_id == identical[1].document_version_id
    assert identical[0].source_file_id == identical[1].source_file_id
    assert {item.version_number for item in identical} == {1}
    assert sum(item.created for item in identical) == 1

    distinct = retain_concurrently(
        (
            command(b"first concurrent version", external_key="concurrent-distinct"),
            command(b"second concurrent version", external_key="concurrent-distinct"),
        ),
        database_url=database_url,
        endpoint=endpoint,
        access_key=access_key,
        secret_key=secret_key,
        bucket=bucket,
    )
    assert distinct[0].document_id == distinct[1].document_id
    assert distinct[0].document_version_id != distinct[1].document_version_id
    assert distinct[0].source_file_id != distinct[1].source_file_id
    assert {item.version_number for item in distinct} == {1, 2}
    assert all(item.created for item in distinct)

    unauthorized = RetainSourceCommand(
        tenant_id=UUID("10000000-0000-0000-0000-000000000999"),
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        external_key="unauthorized",
        title="Unauthorized",
        original_filename="unauthorized.txt",
        media_type="text/plain",
        content=b"must not be stored",
    )
    try:
        service.retain(unauthorized)
    except KnowledgeBaseAccessError:
        pass
    else:
        raise AssertionError("Cross-tenant source retention was accepted")

    with psycopg.connect(database_url) as connection:
        counts = connection.execute(
            """
            select
              (select count(*) from documents where knowledge_base_id = %s),
              (select count(*) from document_versions v join documents d on d.id = v.document_id where d.knowledge_base_id = %s),
              (select count(*) from source_files s join document_versions v on v.id = s.document_version_id join documents d on d.id = v.document_id where d.knowledge_base_id = %s),
              (select count(*) from source_files s join document_versions v on v.id = s.document_version_id where s.checksum_sha256 = v.source_checksum_sha256)
            """,
            (KNOWLEDGE_BASE_ID, KNOWLEDGE_BASE_ID, KNOWLEDGE_BASE_ID),
        ).fetchone()
        assert counts == (3, 5, 5, 5)

        concurrency_rows = connection.execute(
            """
            select d.external_key, array_agg(v.version_number order by v.version_number),
                   count(distinct s.id)
            from documents d
            join document_versions v on v.document_id = d.id
            join source_files s on s.document_version_id = v.id
            where d.knowledge_base_id = %s
              and d.external_key in ('concurrent-identical', 'concurrent-distinct')
            group by d.external_key
            order by d.external_key
            """,
            (KNOWLEDGE_BASE_ID,),
        ).fetchall()
        assert concurrency_rows == [
            ("concurrent-distinct", [1, 2], 2),
            ("concurrent-identical", [1], 1),
        ]

    client = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="us-east-1",
        config=Config(s3={"addressing_style": "path"}),
    )
    objects = client.list_objects_v2(Bucket=bucket, Prefix=f"sources/{TENANT_ID}/{KNOWLEDGE_BASE_ID}/")
    assert objects.get("KeyCount") == 5
    for retained in (first, second, identical[0], *distinct):
        head = client.head_object(Bucket=bucket, Key=retained.object_key)
        assert head["Metadata"]["sha256"] == retained.checksum_sha256

    print("Source retention integration check passed.")


if __name__ == "__main__":
    main()
