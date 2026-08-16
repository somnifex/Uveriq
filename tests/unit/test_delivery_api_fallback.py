from types import SimpleNamespace
from uuid import UUID

from uveriq.delivery_api import RuntimeFacade
from uveriq.domain import SearchMeta, SearchResponse, SearchRoute, TraceStatus
from uveriq.retrieval import DocumentCandidate
from uveriq.vector_retrieval import HybridSearchOutcome

TENANT = UUID("10000000-0000-4000-8000-000000000001")
KB = UUID("20000000-0000-4000-8000-000000000001")


def candidate() -> DocumentCandidate:
    return DocumentCandidate(
        UUID("30000000-0000-4000-8000-000000000001"),
        UUID("40000000-0000-4000-8000-000000000001"),
        "Policy",
        1.0,
        (UUID("50000000-0000-4000-8000-000000000001"),),
        "snippet",
    )


class FailingHybrid:
    async def search_traced(self, **_kwargs):
        raise RuntimeError("secret vector provider detail")


class SuccessfulHybrid:
    def __init__(self, *, reranked: bool) -> None:
        self.reranked = reranked

    async def search_traced(self, **_kwargs):
        return HybridSearchOutcome(
            (candidate(),),
            2,
            1,
            3,
            self.reranked,
            10,
            20,
            5,
            30 if self.reranked else 0,
        )


class RecordingSearch:
    def __init__(self) -> None:
        self.calls = 0

    def search(self, **_kwargs):
        self.calls += 1
        return (candidate(),)


def facade(hybrid, search=None):
    search = search or RecordingSearch()
    assembler = SimpleNamespace(
        assemble=lambda **kwargs: SearchResponse(
            kwargs["query"],
            (),
            (),
            (),
            SearchMeta("request-1", SearchRoute.FAST, 1, (), ()),
        )
    )
    return (
        RuntimeFacade(
            SimpleNamespace(list_documents=lambda **_kwargs: ()),
            search,  # type: ignore[arg-type]
            assembler,  # type: ignore[arg-type]
            SimpleNamespace(),  # type: ignore[arg-type]
            SimpleNamespace(),  # type: ignore[arg-type]
            hybrid,
        ),
        search,
    )


def test_hybrid_failure_degrades_to_published_bm25_with_safe_warning() -> None:
    search = RecordingSearch()
    runtime, _ = facade(FailingHybrid(), search)

    response = runtime.search(tenant_id=TENANT, knowledge_base_id=KB, query="retention", limit=5)

    assert search.calls == 1
    assert response.meta.warnings == ("hybrid_retrieval_degraded",)
    assert response.meta.trace[0].tool == "bm25_search"
    assert response.meta.trace[0].status == TraceStatus.DEGRADED
    assert "secret vector provider detail" not in str(response)


def test_facade_without_hybrid_uses_bm25_without_warning() -> None:
    runtime, _ = facade(None)

    response = runtime.search(tenant_id=TENANT, knowledge_base_id=KB, query="retention", limit=5)

    assert response.meta.warnings == ()
    assert response.meta.trace[0].tool == "bm25_search"
    assert response.meta.trace[0].status == TraceStatus.SUCCEEDED


def test_hybrid_success_emits_bm25_vector_and_rrf_trace_steps() -> None:
    search = RecordingSearch()
    runtime, _ = facade(SuccessfulHybrid(reranked=False), search)

    response = runtime.search(tenant_id=TENANT, knowledge_base_id=KB, query="retention", limit=5)

    assert search.calls == 0
    assert response.meta.warnings == ()
    assert [step.tool for step in response.meta.trace] == [
        "bm25_search",
        "vector_search",
        "rrf_fusion",
    ]
    assert all(step.status == TraceStatus.SUCCEEDED for step in response.meta.trace)


def test_hybrid_success_with_rerank_emits_rerank_trace_step() -> None:
    runtime, _ = facade(SuccessfulHybrid(reranked=True))

    response = runtime.search(tenant_id=TENANT, knowledge_base_id=KB, query="retention", limit=5)

    assert [step.tool for step in response.meta.trace] == [
        "bm25_search",
        "vector_search",
        "rrf_fusion",
        "rerank",
    ]
