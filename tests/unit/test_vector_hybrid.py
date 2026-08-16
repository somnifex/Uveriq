import asyncio
from uuid import UUID, uuid4

import pytest

from uveriq.providers import EmbeddingResult, RerankResult
from uveriq.retrieval import DocumentCandidate, IndexDocument
from uveriq.vector_retrieval import (
    EmbeddingIdentity,
    HybridSearchService,
    VectorIndexService,
    VectorPlan,
    aggregate_hits,
    reciprocal_rank_fusion,
)

TENANT_ID = UUID("10000000-0000-0000-0000-000000001101")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000001101")
IDENTITY = EmbeddingIdentity("fake", "fixture-embedding", "1", 3)


def document(content: str = "canonical evidence") -> IndexDocument:
    return IndexDocument(
        uuid4(), uuid4(), None, uuid4(), uuid4(), uuid4(), uuid4(),
        TENANT_ID, KNOWLEDGE_BASE_ID, "Policy", "leaf", content, 2,
    )


class FakeEmbeddingProvider:
    def __init__(self) -> None:
        self.calls = 0

    async def embed(self, request):
        self.calls += 1
        return EmbeddingResult(
            tuple((float(len(text)), 1.0, 0.5) for text in request.texts),
            IDENTITY.model,
        )


class FakeVectorRepository:
    def __init__(self, item: IndexDocument) -> None:
        self.item = item
        self.cached: dict[UUID, tuple[float, ...]] = {}
        self.generation_id = item.generation_id
        self.status = "building"

    def prepare(self, **values):
        return VectorPlan(
            self.generation_id, "vectors", self.status, (self.item,), dict(self.cached)
        )

    def save_vectors(self, identity, documents, vectors):
        self.cached.update((item.chunk_id, vector) for item, vector in zip(documents, vectors))

    def succeed(self, generation_id, item_count):
        self.status = f"ready:{item_count}"

    def fail(self, generation_id, error_code):
        self.status = error_code


class FakeVectorBackend:
    def ensure_index(self, index_name, dimensions):
        assert dimensions == 3

    def upsert(self, index_name, documents, vectors):
        assert set(vectors) == {documents[0].chunk_id}


def test_vector_index_retry_reuses_cached_embedding() -> None:
    item = document()
    repository = FakeVectorRepository(item)
    provider = FakeEmbeddingProvider()
    service = VectorIndexService(repository, FakeVectorBackend(), provider, IDENTITY)

    asyncio.run(
        service.index(
            tenant_id=TENANT_ID,
            projection_id=item.projection_id,
            build_key="retry-fixture",
        )
    )
    asyncio.run(
        service.index(
            tenant_id=TENANT_ID,
            projection_id=item.projection_id,
            build_key="retry-fixture",
        )
    )

    assert provider.calls == 1
    assert repository.status == "ready:1"


def test_vector_index_ready_build_is_not_rewritten() -> None:
    item = document()
    repository = FakeVectorRepository(item)
    repository.status = "ready"
    provider = FakeEmbeddingProvider()
    service = VectorIndexService(repository, FakeVectorBackend(), provider, IDENTITY)

    plan = asyncio.run(
        service.index(
            tenant_id=TENANT_ID,
            projection_id=item.projection_id,
            build_key="ready-fixture",
        )
    )

    assert plan.status == "ready"
    assert provider.calls == 0


def candidate(identifier: int, score: float) -> DocumentCandidate:
    return DocumentCandidate(
        UUID(f"00000000-0000-0000-0000-{identifier:012d}"),
        uuid4(),
        f"Document {identifier}",
        score,
        (uuid4(),),
        f"snippet {identifier}",
    )


def test_rrf_uses_rank_not_incompatible_backend_score_scale() -> None:
    one, two = candidate(1, 10000.0), candidate(2, 1.0)
    fused = reciprocal_rank_fusion(((one, two), (two, one)), limit=2)

    assert [item.document_id for item in fused] == [one.document_id, two.document_id]
    assert fused[0].score == fused[1].score


def test_vector_aggregation_and_rrf_keep_document_versions_distinct() -> None:
    document_id = uuid4()
    version_one, version_two = uuid4(), uuid4()
    hits = tuple(
        {
            "document_id": str(document_id),
            "document_version_id": str(version_id),
            "chunk_id": str(uuid4()),
            "title": "Policy",
            "score": score,
            "snippet": "policy",
        }
        for version_id, score in ((version_one, 2.0), (version_two, 1.0))
    )

    aggregated = aggregate_hits(hits, 10)
    fused = reciprocal_rank_fusion((aggregated,), limit=10)

    assert {item.document_version_id for item in aggregated} == {version_one, version_two}
    assert {item.document_version_id for item in fused} == {version_one, version_two}


class StaticLexical:
    def __init__(self, values):
        self.values = values

    def search(self, **values):
        return self.values


class StaticVector:
    def __init__(self, values):
        self.values = values

    async def search(self, **values):
        return self.values


class RecordingReranker:
    def __init__(self) -> None:
        self.candidate_count = 0

    async def rerank(self, request):
        self.candidate_count = len(request.candidates)
        return tuple(
            RerankResult(item.id, float(index))
            for index, item in enumerate(request.candidates, start=1)
        )


def test_hybrid_reranking_is_bounded_and_validated() -> None:
    values = tuple(candidate(index, float(100 - index)) for index in range(1, 8))
    reranker = RecordingReranker()
    service = HybridSearchService(
        StaticLexical(values), StaticVector(tuple(reversed(values))), reranker, rerank_budget=4
    )

    results = asyncio.run(
        service.search(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            query="policy",
            limit=2,
        )
    )

    assert reranker.candidate_count == 4
    assert len(results) == 2
    assert results[0].score > results[1].score


class InvalidEmbeddingProvider:
    async def embed(self, request):
        return EmbeddingResult(((1.0, 2.0),), IDENTITY.model)


def test_vector_index_rejects_wrong_dimensions_before_backend_write() -> None:
    item = document()
    repository = FakeVectorRepository(item)
    service = VectorIndexService(repository, FakeVectorBackend(), InvalidEmbeddingProvider(), IDENTITY)

    with pytest.raises(ValueError, match="dimension"):
        asyncio.run(
            service.index(
                tenant_id=TENANT_ID,
                projection_id=item.projection_id,
                build_key="dimension-fixture",
            )
        )
    assert repository.status == "vector_index_failure"
