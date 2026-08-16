from types import SimpleNamespace
from uuid import UUID

from uveriq.delivery_api import AssembleCandidateRequest, create_app, _document_candidate
from uveriq.domain import SearchResponse, SearchMeta, SearchRoute
from uveriq.retrieval import DocumentCandidate

TENANT_ID = UUID("10000000-0000-4000-8000-000000000001")
KB_ID = UUID("20000000-0000-4000-8000-000000000001")


def test_document_candidate_converts_the_wire_shape() -> None:
    value = AssembleCandidateRequest(
        document_id=UUID("30000000-0000-4000-8000-000000000001"),
        document_version_id=UUID("40000000-0000-4000-8000-000000000001"),
        title="Policy",
        score=1.0,
        chunk_ids=[UUID("50000000-0000-4000-8000-000000000001")],
        snippet="canonical evidence",
    )

    candidate = _document_candidate(value)

    assert candidate.document_id == value.document_id
    assert candidate.document_version_id == value.document_version_id
    assert candidate.chunk_ids == (value.chunk_ids[0],)


def assemble_endpoint(app):
    return next(
        route.endpoint
        for route in app.routes
        if getattr(route, "path", None)
        == "/internal/v1/knowledge-bases/{knowledge_base_id}/search/assemble"
    )


def test_internal_assemble_endpoint_forwards_selected_candidates() -> None:
    received: dict[str, object] = {}

    def assemble(**kwargs):
        received["tenant_id"] = kwargs["tenant_id"]
        received["knowledge_base_id"] = kwargs["knowledge_base_id"]
        received["query"] = kwargs["query"]
        received["candidates"] = kwargs["candidates"]
        candidate = kwargs["candidates"][0]
        return SearchResponse(
            kwargs["query"],
            (),
            (),
            (),
            SearchMeta("assembled-1", SearchRoute.FAST, 1, (), ()),
        )

    runtime = SimpleNamespace(assemble=assemble)
    app = create_app(
        runtime=runtime,  # type: ignore[arg-type]
        object_store=SimpleNamespace(),  # type: ignore[arg-type]
        internal_token="internal-secret",
    )

    response = assemble_endpoint(app)(
        knowledge_base_id=KB_ID,
        payload=SimpleNamespace(
            query="retention",
            request_id=None,
            candidates=[
                AssembleCandidateRequest(
                    document_id=UUID("30000000-0000-4000-8000-000000000001"),
                    document_version_id=UUID("40000000-0000-4000-8000-000000000001"),
                    title="Policy",
                    score=1.0,
                    chunk_ids=[UUID("50000000-0000-4000-8000-000000000001")],
                    snippet="canonical evidence",
                )
            ],
        ),
        authorization="Bearer internal-secret",
        x_tenant_id=str(TENANT_ID),
    )

    assert received["tenant_id"] == TENANT_ID
    assert received["knowledge_base_id"] == KB_ID
    assert received["query"] == "retention"
    assert isinstance(received["candidates"], tuple)
    assert isinstance(received["candidates"][0], DocumentCandidate)
    assert response["meta"]["route"] == "fast"
