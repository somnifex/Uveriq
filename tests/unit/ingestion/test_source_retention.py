from hashlib import sha256
from uuid import UUID, uuid4

import pytest

from uveriq.ingestion import (
    KnowledgeBaseAccessError,
    RetainSourceCommand,
    RetainedSource,
    SourceRetentionService,
)


class MemoryObjectStore:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str, str]] = {}

    def put_immutable(
        self,
        *,
        key: str,
        content: bytes,
        media_type: str,
        checksum_sha256: str,
    ) -> bool:
        existing = self.objects.get(key)
        value = (content, media_type, checksum_sha256)
        if existing is not None and existing != value:
            raise AssertionError("immutable object changed")
        self.objects[key] = value
        return existing is None


class MemoryRepository:
    def __init__(self, tenant_id: UUID, knowledge_base_id: UUID) -> None:
        self.tenant_id = tenant_id
        self.knowledge_base_id = knowledge_base_id
        self.documents: dict[str, UUID] = {}
        self.versions: dict[tuple[UUID, str], RetainedSource] = {}

    def authorize(self, *, tenant_id: UUID, knowledge_base_id: UUID) -> None:
        if tenant_id != self.tenant_id or knowledge_base_id != self.knowledge_base_id:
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
        self.authorize(tenant_id=tenant_id, knowledge_base_id=knowledge_base_id)
        document_id = self.documents.setdefault(external_key, uuid4())
        key = (document_id, checksum_sha256)
        existing = self.versions.get(key)
        if existing is not None:
            return RetainedSource(
                document_id=existing.document_id,
                document_version_id=existing.document_version_id,
                source_file_id=existing.source_file_id,
                version_number=existing.version_number,
                object_key=existing.object_key,
                checksum_sha256=existing.checksum_sha256,
                created=False,
            )
        retained = RetainedSource(
            document_id=document_id,
            document_version_id=uuid4(),
            source_file_id=uuid4(),
            version_number=1 + sum(document == document_id for document, _checksum in self.versions),
            object_key=object_key,
            checksum_sha256=checksum_sha256,
            created=True,
        )
        self.versions[key] = retained
        return retained


def command(tenant_id: UUID, knowledge_base_id: UUID, content: bytes) -> RetainSourceCommand:
    return RetainSourceCommand(
        tenant_id=tenant_id,
        knowledge_base_id=knowledge_base_id,
        external_key="policy",
        title="Policy",
        original_filename="policy.txt",
        media_type="text/plain",
        content=content,
    )


def test_identical_retry_reuses_object_version_and_source_file() -> None:
    tenant_id = uuid4()
    knowledge_base_id = uuid4()
    store = MemoryObjectStore()
    repository = MemoryRepository(tenant_id, knowledge_base_id)
    service = SourceRetentionService(store, repository)

    first = service.retain(command(tenant_id, knowledge_base_id, b"version one"))
    second = service.retain(command(tenant_id, knowledge_base_id, b"version one"))

    assert first.created is True
    assert second.created is False
    assert first.document_version_id == second.document_version_id
    assert first.source_file_id == second.source_file_id
    assert len(store.objects) == 1
    assert len(repository.versions) == 1
    assert first.checksum_sha256 == sha256(b"version one").hexdigest()


def test_changed_content_creates_next_version_and_new_object() -> None:
    tenant_id = uuid4()
    knowledge_base_id = uuid4()
    store = MemoryObjectStore()
    repository = MemoryRepository(tenant_id, knowledge_base_id)
    service = SourceRetentionService(store, repository)

    first = service.retain(command(tenant_id, knowledge_base_id, b"version one"))
    second = service.retain(command(tenant_id, knowledge_base_id, b"version two"))

    assert first.document_id == second.document_id
    assert (first.version_number, second.version_number) == (1, 2)
    assert first.object_key != second.object_key
    assert len(store.objects) == 2


def test_cross_tenant_request_is_rejected_before_object_write() -> None:
    tenant_id = uuid4()
    knowledge_base_id = uuid4()
    store = MemoryObjectStore()
    repository = MemoryRepository(tenant_id, knowledge_base_id)
    service = SourceRetentionService(store, repository)

    with pytest.raises(KnowledgeBaseAccessError):
        service.retain(command(uuid4(), knowledge_base_id, b"not authorized"))

    assert store.objects == {}


def test_empty_content_is_rejected() -> None:
    tenant_id = uuid4()
    knowledge_base_id = uuid4()
    service = SourceRetentionService(
        MemoryObjectStore(),
        MemoryRepository(tenant_id, knowledge_base_id),
    )

    with pytest.raises(ValueError, match="content"):
        service.retain(command(tenant_id, knowledge_base_id, b""))
