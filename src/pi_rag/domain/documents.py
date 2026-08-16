from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


def _require_text(value: str, field: str) -> None:
    if not value.strip():
        raise ValueError(f"{field} must not be empty")


def _require_sha256(value: str) -> None:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise ValueError("checksum must be a lowercase SHA-256 hex digest")


class DocumentVersionStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True, slots=True)
class KnowledgeBase:
    id: UUID
    tenant_id: UUID
    slug: str
    name: str
    created_at: datetime

    def __post_init__(self) -> None:
        _require_text(self.slug, "slug")
        _require_text(self.name, "name")


@dataclass(frozen=True, slots=True)
class Document:
    id: UUID
    knowledge_base_id: UUID
    title: str
    external_key: str | None
    created_at: datetime

    def __post_init__(self) -> None:
        _require_text(self.title, "title")
        if self.external_key is not None:
            _require_text(self.external_key, "external_key")


@dataclass(frozen=True, slots=True)
class DocumentVersion:
    id: UUID
    document_id: UUID
    version_number: int
    source_checksum_sha256: str
    status: DocumentVersionStatus
    created_at: datetime

    def __post_init__(self) -> None:
        if self.version_number < 1:
            raise ValueError("version_number must be positive")
        _require_sha256(self.source_checksum_sha256)


@dataclass(frozen=True, slots=True)
class SourceFile:
    id: UUID
    document_version_id: UUID
    object_key: str
    original_filename: str
    media_type: str
    byte_size: int
    checksum_sha256: str
    created_at: datetime

    def __post_init__(self) -> None:
        _require_text(self.object_key, "object_key")
        _require_text(self.original_filename, "original_filename")
        _require_text(self.media_type, "media_type")
        if self.byte_size < 0:
            raise ValueError("byte_size must not be negative")
        _require_sha256(self.checksum_sha256)


@dataclass(frozen=True, slots=True)
class CanonicalDocument:
    id: UUID
    document_version_id: UUID
    canonical_format: str
    schema_version: str
    parser_name: str
    parser_version: str
    created_at: datetime

    def __post_init__(self) -> None:
        for field in ("canonical_format", "schema_version", "parser_name", "parser_version"):
            _require_text(getattr(self, field), field)


@dataclass(frozen=True, slots=True)
class DocumentNode:
    id: UUID
    canonical_document_id: UUID
    ordinal: int
    kind: str
    content: str
    source_location: Mapping[str, object]
    created_at: datetime

    def __post_init__(self) -> None:
        if self.ordinal < 0:
            raise ValueError("ordinal must not be negative")
        _require_text(self.kind, "kind")
        _require_text(self.content, "content")
