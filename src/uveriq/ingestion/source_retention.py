from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from typing import Protocol
from uuid import UUID

from uveriq.storage import ObjectStore


class KnowledgeBaseAccessError(ValueError):
    pass


class IngestionIntegrityError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class RetainSourceCommand:
    tenant_id: UUID
    knowledge_base_id: UUID
    external_key: str
    title: str
    original_filename: str
    media_type: str
    content: bytes


@dataclass(frozen=True, slots=True)
class RetainedSource:
    document_id: UUID
    document_version_id: UUID
    source_file_id: UUID
    version_number: int
    object_key: str
    checksum_sha256: str
    created: bool


class SourceIngestionRepository(Protocol):
    def authorize(self, *, tenant_id: UUID, knowledge_base_id: UUID) -> None: ...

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
    ) -> RetainedSource: ...


class SourceRetentionService:
    def __init__(self, object_store: ObjectStore, repository: SourceIngestionRepository) -> None:
        self._object_store = object_store
        self._repository = repository

    def retain(self, command: RetainSourceCommand) -> RetainedSource:
        for value, field in (
            (command.external_key, "external_key"),
            (command.title, "title"),
            (command.original_filename, "original_filename"),
            (command.media_type, "media_type"),
        ):
            if not value.strip():
                raise ValueError(f"{field} must not be empty")
        if not command.content:
            raise ValueError("content must not be empty")

        self._repository.authorize(
            tenant_id=command.tenant_id,
            knowledge_base_id=command.knowledge_base_id,
        )
        checksum = sha256(command.content).hexdigest()
        object_key = (
            f"sources/{command.tenant_id}/{command.knowledge_base_id}/{checksum}"
        )
        self._object_store.put_immutable(
            key=object_key,
            content=command.content,
            media_type=command.media_type,
            checksum_sha256=checksum,
        )
        retained = self._repository.retain(
            tenant_id=command.tenant_id,
            knowledge_base_id=command.knowledge_base_id,
            external_key=command.external_key,
            title=command.title,
            original_filename=command.original_filename,
            media_type=command.media_type,
            byte_size=len(command.content),
            object_key=object_key,
            checksum_sha256=checksum,
        )
        if retained.object_key != object_key or retained.checksum_sha256 != checksum:
            raise IngestionIntegrityError("Retained source identity does not match uploaded content.")
        return retained
