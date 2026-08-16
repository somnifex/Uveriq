from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID


@dataclass(frozen=True, slots=True)
class IndexDocument:
    generation_id: UUID
    chunk_id: UUID
    parent_chunk_id: UUID | None
    projection_id: UUID
    canonical_document_id: UUID
    document_id: UUID
    document_version_id: UUID
    tenant_id: UUID
    knowledge_base_id: UUID
    title: str
    kind: str
    content: str
    token_count: int


@dataclass(frozen=True, slots=True)
class IndexGeneration:
    id: UUID
    index_name: str
    status: str
    documents: tuple[IndexDocument, ...]


class IndexGenerationRepository(Protocol):
    def prepare(
        self, *, tenant_id: UUID, projection_id: UUID, build_key: str
    ) -> IndexGeneration: ...
    def succeed(self, generation_id: UUID, item_count: int) -> None: ...
    def fail(self, generation_id: UUID, error_code: str) -> None: ...


class LexicalIndexBackend(Protocol):
    def ensure_index(self, index_name: str) -> None: ...
    def upsert(self, index_name: str, documents: tuple[IndexDocument, ...]) -> None: ...
    def search(
        self,
        index_name: str,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        generation_ids: tuple[UUID, ...],
        query: str,
        limit: int,
    ) -> tuple[dict[str, object], ...]: ...


class LexicalIndexService:
    def __init__(self, repository: IndexGenerationRepository, backend: LexicalIndexBackend) -> None:
        self._repository = repository
        self._backend = backend

    def index(
        self, *, tenant_id: UUID, projection_id: UUID, build_key: str
    ) -> IndexGeneration:
        if not build_key:
            raise ValueError("Index build key is required")
        generation = self._repository.prepare(
            tenant_id=tenant_id,
            projection_id=projection_id,
            build_key=build_key,
        )
        if generation.status == "ready":
            return generation
        try:
            self._backend.ensure_index(generation.index_name)
            self._backend.upsert(generation.index_name, generation.documents)
        except Exception:
            self._repository.fail(generation.id, "backend_failure")
            raise
        self._repository.succeed(generation.id, len(generation.documents))
        return generation


@dataclass(frozen=True, slots=True)
class DocumentCandidate:
    document_id: UUID
    document_version_id: UUID
    title: str
    score: float
    chunk_ids: tuple[UUID, ...]
    snippet: str


class PublicationRepository(Protocol):
    def published_generation_ids(
        self, *, tenant_id: UUID, knowledge_base_id: UUID
    ) -> tuple[UUID, ...]: ...

    def published_vector_generation_ids(
        self, *, tenant_id: UUID, knowledge_base_id: UUID, backend: str
    ) -> tuple[UUID, ...]: ...


class BM25SearchService:
    def __init__(
        self,
        publication_repository: PublicationRepository,
        backend: LexicalIndexBackend,
        *,
        index_name: str = "pi-rag-chunks-v1",
    ) -> None:
        self._publication_repository = publication_repository
        self._backend = backend
        self._index_name = index_name

    def search(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        query: str,
        limit: int = 10,
    ) -> tuple[DocumentCandidate, ...]:
        if not query.strip() or limit < 1 or limit > 100:
            raise ValueError("Query and limit are invalid")
        generation_ids = self._publication_repository.published_generation_ids(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
        )
        if not generation_ids:
            return ()
        hits = self._backend.search(
            self._index_name,
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            generation_ids=generation_ids,
            query=query,
            limit=limit,
        )
        grouped: dict[tuple[UUID, UUID], DocumentCandidate] = {}
        for hit in hits:
            document_id = UUID(str(hit["document_id"]))
            document_version_id = UUID(str(hit["document_version_id"]))
            chunk_id = UUID(str(hit["chunk_id"]))
            key = (document_id, document_version_id)
            current = grouped.get(key)
            if current is None:
                grouped[key] = DocumentCandidate(
                    document_id=document_id,
                    document_version_id=document_version_id,
                    title=str(hit["title"]),
                    score=float(hit["score"]),
                    chunk_ids=(chunk_id,),
                    snippet=str(hit["snippet"]),
                )
            else:
                grouped[key] = DocumentCandidate(
                    current.document_id,
                    current.document_version_id,
                    current.title,
                    max(current.score, float(hit["score"])),
                    (*current.chunk_ids, chunk_id),
                    current.snippet,
                )
        return tuple(
            sorted(
                grouped.values(),
                key=lambda item: (
                    -item.score,
                    str(item.document_id),
                    str(item.document_version_id),
                ),
            )[:limit]
        )
