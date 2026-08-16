from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class PreviewSpan:
    document_node_id: UUID
    start_char: int
    end_char: int
    source_location: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class PreviewChunk:
    id: UUID
    ordinal: int
    kind: str
    parent_chunk_id: UUID | None
    content: str
    token_count: int
    spans: tuple[PreviewSpan, ...]


@dataclass(frozen=True, slots=True)
class ChunkPreview:
    projection_id: UUID
    chunks: tuple[PreviewChunk, ...]


class ChunkPreviewRepository(Protocol):
    def read(self, *, tenant_id: UUID, projection_id: UUID) -> ChunkPreview: ...


class ChunkPreviewService:
    def __init__(self, repository: ChunkPreviewRepository) -> None:
        self._repository = repository

    def read(self, *, tenant_id: UUID, projection_id: UUID) -> ChunkPreview:
        return self._repository.read(tenant_id=tenant_id, projection_id=projection_id)
