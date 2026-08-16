from __future__ import annotations

import hashlib
import math
import time
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from pi_rag.providers import (
    EmbeddingProvider,
    EmbeddingRequest,
    RerankCandidate,
    RerankProvider,
    RerankRequest,
)
from pi_rag.retrieval import (
    BM25SearchService,
    DocumentCandidate,
    IndexDocument,
    PublicationRepository,
)


@dataclass(frozen=True, slots=True)
class EmbeddingIdentity:
    provider: str
    model: str
    model_version: str
    dimensions: int

    def __post_init__(self) -> None:
        if not self.provider or not self.model or not self.model_version or self.dimensions < 1:
            raise ValueError("Embedding identity is invalid")


def embedding_identity_digest(identity: EmbeddingIdentity) -> str:
    value = "\0".join(
        (identity.provider, identity.model, identity.model_version, str(identity.dimensions))
    )
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def embedding_backend(identity: EmbeddingIdentity) -> str:
    return f"opensearch-vector:{embedding_identity_digest(identity)}"


def embedding_index_name(identity: EmbeddingIdentity) -> str:
    return f"pi-rag-vectors-v1-{embedding_identity_digest(identity)[:12]}"


@dataclass(frozen=True, slots=True)
class VectorPlan:
    generation_id: UUID
    index_name: str
    status: str
    documents: tuple[IndexDocument, ...]
    vectors: dict[UUID, tuple[float, ...]]


class VectorRepository(Protocol):
    def prepare(
        self,
        *,
        tenant_id: UUID,
        projection_id: UUID,
        identity: EmbeddingIdentity,
        build_key: str,
    ) -> VectorPlan: ...

    def save_vectors(
        self,
        identity: EmbeddingIdentity,
        documents: tuple[IndexDocument, ...],
        vectors: tuple[tuple[float, ...], ...],
    ) -> None: ...

    def succeed(self, generation_id: UUID, item_count: int) -> None: ...
    def fail(self, generation_id: UUID, error_code: str) -> None: ...


class VectorIndexBackend(Protocol):
    def ensure_index(self, index_name: str, dimensions: int) -> None: ...
    def upsert(
        self,
        index_name: str,
        documents: tuple[IndexDocument, ...],
        vectors: dict[UUID, tuple[float, ...]],
    ) -> None: ...
    def search(
        self,
        index_name: str,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        generation_ids: tuple[UUID, ...],
        vector: tuple[float, ...],
        limit: int,
    ) -> tuple[dict[str, object], ...]: ...


def validate_vectors(
    vectors: tuple[tuple[float, ...], ...],
    *,
    expected_count: int,
    dimensions: int,
) -> None:
    if len(vectors) != expected_count:
        raise ValueError("Embedding provider returned an unexpected vector count")
    if any(len(vector) != dimensions for vector in vectors):
        raise ValueError("Embedding provider returned an unexpected dimension")
    if any(not math.isfinite(value) for vector in vectors for value in vector):
        raise ValueError("Embedding provider returned a non-finite value")


class VectorIndexService:
    def __init__(
        self,
        repository: VectorRepository,
        backend: VectorIndexBackend,
        provider: EmbeddingProvider,
        identity: EmbeddingIdentity,
    ) -> None:
        self._repository = repository
        self._backend = backend
        self._provider = provider
        self._identity = identity

    async def index(self, *, tenant_id: UUID, projection_id: UUID, build_key: str) -> VectorPlan:
        if not build_key:
            raise ValueError("Vector build key is required")
        plan = self._repository.prepare(
            tenant_id=tenant_id,
            projection_id=projection_id,
            identity=self._identity,
            build_key=build_key,
        )
        if plan.status == "ready":
            return plan
        vectors = dict(plan.vectors)
        missing = tuple(document for document in plan.documents if document.chunk_id not in vectors)
        try:
            if missing:
                result = await self._provider.embed(
                    EmbeddingRequest(tuple(document.content for document in missing))
                )
                if result.model != self._identity.model:
                    raise ValueError("Embedding provider model identity changed")
                validate_vectors(
                    result.vectors,
                    expected_count=len(missing),
                    dimensions=self._identity.dimensions,
                )
                self._repository.save_vectors(self._identity, missing, result.vectors)
                vectors.update(
                    (document.chunk_id, vector)
                    for document, vector in zip(missing, result.vectors, strict=True)
                )
            self._backend.ensure_index(plan.index_name, self._identity.dimensions)
            self._backend.upsert(plan.index_name, plan.documents, vectors)
        except Exception:
            self._repository.fail(plan.generation_id, "vector_index_failure")
            raise
        self._repository.succeed(plan.generation_id, len(plan.documents))
        return VectorPlan(plan.generation_id, plan.index_name, "ready", plan.documents, vectors)


def aggregate_hits(hits: tuple[dict[str, object], ...], limit: int) -> tuple[DocumentCandidate, ...]:
    grouped: dict[tuple[UUID, UUID], DocumentCandidate] = {}
    for hit in hits:
        document_id = UUID(str(hit["document_id"]))
        document_version_id = UUID(str(hit["document_version_id"]))
        chunk_id = UUID(str(hit["chunk_id"]))
        key = (document_id, document_version_id)
        current = grouped.get(key)
        if current is None:
            grouped[key] = DocumentCandidate(
                document_id,
                document_version_id,
                str(hit["title"]),
                float(hit["score"]),
                (chunk_id,),
                str(hit["snippet"]),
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
            key=lambda item: (-item.score, str(item.document_id), str(item.document_version_id)),
        )[:limit]
    )


class VectorSearchService:
    def __init__(
        self,
        publication_repository: PublicationRepository,
        backend: VectorIndexBackend,
        provider: EmbeddingProvider,
        identity: EmbeddingIdentity,
    ) -> None:
        self._publication_repository = publication_repository
        self._backend = backend
        self._provider = provider
        self._identity = identity
        self._index_name = embedding_index_name(identity)

    async def search(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        query: str,
        limit: int = 10,
    ) -> tuple[DocumentCandidate, ...]:
        generation_ids = self._publication_repository.published_vector_generation_ids(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            backend=embedding_backend(self._identity),
        )
        if not generation_ids:
            return ()
        result = await self._provider.embed(EmbeddingRequest((query,)))
        if result.model != self._identity.model:
            raise ValueError("Embedding provider model identity changed")
        validate_vectors(result.vectors, expected_count=1, dimensions=self._identity.dimensions)
        hits = self._backend.search(
            self._index_name,
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            generation_ids=generation_ids,
            vector=result.vectors[0],
            limit=limit,
        )
        return aggregate_hits(hits, limit)


def reciprocal_rank_fusion(
    rankings: tuple[tuple[DocumentCandidate, ...], ...],
    *,
    limit: int,
    rank_constant: int = 60,
) -> tuple[DocumentCandidate, ...]:
    scores: dict[tuple[UUID, UUID], float] = {}
    values: dict[tuple[UUID, UUID], DocumentCandidate] = {}
    chunks: dict[tuple[UUID, UUID], list[UUID]] = {}
    for ranking in rankings:
        for rank, candidate in enumerate(ranking, start=1):
            key = (candidate.document_id, candidate.document_version_id)
            scores[key] = scores.get(key, 0.0) + 1 / (rank_constant + rank)
            values.setdefault(key, candidate)
            bucket = chunks.setdefault(key, [])
            bucket.extend(chunk for chunk in candidate.chunk_ids if chunk not in bucket)
    fused = [
        DocumentCandidate(
            candidate.document_id,
            candidate.document_version_id,
            candidate.title,
            scores[key],
            tuple(chunks[key]),
            candidate.snippet,
        )
        for key, candidate in values.items()
    ]
    return tuple(sorted(fused, key=lambda item: (-item.score, str(item.document_id)))[:limit])


@dataclass(frozen=True, slots=True)
class HybridSearchOutcome:
    candidates: tuple[DocumentCandidate, ...]
    lexical_count: int
    vector_count: int
    fused_count: int
    reranked: bool
    lexical_ms: int
    vector_ms: int
    fusion_ms: int
    rerank_ms: int


class HybridSearchService:
    def __init__(
        self,
        lexical: BM25SearchService,
        vector: VectorSearchService,
        reranker: RerankProvider | None = None,
        *,
        rerank_budget: int = 20,
    ) -> None:
        self._lexical = lexical
        self._vector = vector
        self._reranker = reranker
        self._rerank_budget = rerank_budget

    async def search(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        query: str,
        limit: int = 10,
    ) -> tuple[DocumentCandidate, ...]:
        return (await self.search_traced(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            query=query,
            limit=limit,
        )).candidates

    async def search_traced(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        query: str,
        limit: int = 10,
    ) -> HybridSearchOutcome:
        candidate_limit = max(limit, self._rerank_budget if self._reranker else limit)
        started = time.monotonic()
        lexical = self._lexical.search(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            query=query,
            limit=candidate_limit,
        )
        lexical_ms = max(0, int((time.monotonic() - started) * 1000))
        started = time.monotonic()
        vector = await self._vector.search(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            query=query,
            limit=candidate_limit,
        )
        vector_ms = max(0, int((time.monotonic() - started) * 1000))
        started = time.monotonic()
        fused = reciprocal_rank_fusion((lexical, vector), limit=candidate_limit)
        fusion_ms = max(0, int((time.monotonic() - started) * 1000))
        if self._reranker is None or not fused:
            return HybridSearchOutcome(
                fused[:limit],
                len(lexical),
                len(vector),
                len(fused),
                False,
                lexical_ms,
                vector_ms,
                fusion_ms,
                0,
            )
        bounded = fused[: self._rerank_budget]
        started = time.monotonic()
        results = await self._reranker.rerank(
            RerankRequest(
                query,
                tuple(
                    RerankCandidate(
                        f"{item.document_id}:{item.document_version_id}",
                        item.snippet,
                    )
                    for item in bounded
                ),
                min(limit, len(bounded)),
            )
        )
        rerank_ms = max(0, int((time.monotonic() - started) * 1000))
        by_id = {
            f"{item.document_id}:{item.document_version_id}": item
            for item in bounded
        }
        if len({result.candidate_id for result in results}) != len(results):
            raise ValueError("Rerank provider returned duplicate candidates")
        if any(result.candidate_id not in by_id or not math.isfinite(result.score) for result in results):
            raise ValueError("Rerank provider returned an invalid candidate")
        ordered = tuple(
            DocumentCandidate(
                by_id[result.candidate_id].document_id,
                by_id[result.candidate_id].document_version_id,
                by_id[result.candidate_id].title,
                result.score,
                by_id[result.candidate_id].chunk_ids,
                by_id[result.candidate_id].snippet,
            )
            for result in sorted(results, key=lambda item: (-item.score, item.candidate_id))[:limit]
        )
        return HybridSearchOutcome(
            ordered,
            len(lexical),
            len(vector),
            len(fused),
            True,
            lexical_ms,
            vector_ms,
            fusion_ms,
            rerank_ms,
        )
