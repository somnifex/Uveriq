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
        raise ValueError("hash must be a lowercase SHA-256 hex digest")


class ChunkingStrategy(StrEnum):
    FIXED_TOKEN = "fixed-token"
    STRUCTURE_AWARE = "structure-aware"
    PARENT_CHILD = "parent-child"
    TABLE_AWARE = "table-aware"
    SEMANTIC = "semantic"
    FAQ_AWARE = "faq-aware"
    CLAUSE_AWARE = "clause-aware"
    CODE_AWARE = "code-aware"


class ProjectionStatus(StrEnum):
    PENDING = "pending"
    BUILDING = "building"
    READY = "ready"
    FAILED = "failed"


class ChunkKind(StrEnum):
    LEAF = "leaf"
    PARENT = "parent"
    CHILD = "child"


@dataclass(frozen=True, slots=True)
class IngestionProfile:
    id: UUID
    knowledge_base_id: UUID
    name: str
    version: int
    strategy: ChunkingStrategy
    configuration: Mapping[str, object]
    configuration_sha256: str
    created_at: datetime

    def __post_init__(self) -> None:
        _require_text(self.name, "name")
        if self.version < 1:
            raise ValueError("version must be positive")
        _require_sha256(self.configuration_sha256)


@dataclass(frozen=True, slots=True)
class ChunkProjection:
    id: UUID
    canonical_document_id: UUID
    ingestion_profile_id: UUID
    chunker_name: str
    chunker_version: str
    configuration_sha256: str
    status: ProjectionStatus
    created_at: datetime

    def __post_init__(self) -> None:
        _require_text(self.chunker_name, "chunker_name")
        _require_text(self.chunker_version, "chunker_version")
        _require_sha256(self.configuration_sha256)


def _validate_span(ordinal: int, start_char: int, end_char: int) -> None:
    if ordinal < 0:
        raise ValueError("ordinal must not be negative")
    if start_char < 0 or end_char <= start_char:
        raise ValueError("span must be a nonempty half-open character range")


@dataclass(frozen=True, slots=True)
class Chunk:
    id: UUID
    chunk_projection_id: UUID
    ordinal: int
    content: str
    token_count: int
    created_at: datetime
    kind: ChunkKind = ChunkKind.LEAF
    parent_chunk_id: UUID | None = None

    def __post_init__(self) -> None:
        if self.ordinal < 0:
            raise ValueError("ordinal must not be negative")
        _require_text(self.content, "content")
        if self.token_count < 1:
            raise ValueError("token_count must be positive")
        if (self.kind == ChunkKind.CHILD) != (self.parent_chunk_id is not None):
            raise ValueError("only child chunks require a parent")


@dataclass(frozen=True, slots=True)
class ChunkSpan:
    id: UUID
    chunk_id: UUID
    document_node_id: UUID
    ordinal: int
    start_char: int
    end_char: int

    def __post_init__(self) -> None:
        _validate_span(self.ordinal, self.start_char, self.end_char)


@dataclass(frozen=True, slots=True)
class Evidence:
    id: UUID
    canonical_document_id: UUID
    evidence_key_sha256: str
    text: str
    content_sha256: str
    created_at: datetime

    def __post_init__(self) -> None:
        _require_text(self.text, "text")
        _require_sha256(self.evidence_key_sha256)
        _require_sha256(self.content_sha256)


@dataclass(frozen=True, slots=True)
class EvidenceSpan:
    id: UUID
    evidence_id: UUID
    document_node_id: UUID
    ordinal: int
    start_char: int
    end_char: int
    source_location: Mapping[str, object]

    def __post_init__(self) -> None:
        _validate_span(self.ordinal, self.start_char, self.end_char)
