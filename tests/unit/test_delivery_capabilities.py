from types import SimpleNamespace
from uuid import UUID

import pytest
from fastapi import HTTPException

from uveriq.delivery_api import BM25ReadinessService, RetrievalReadinessService, create_app
from uveriq.ingestion import KnowledgeBaseAccessError

TENANT_ID = UUID("10000000-0000-4000-8000-000000001101")
KNOWLEDGE_BASE_ID = UUID("20000000-0000-4000-8000-000000001101")
GENERATION_ID = UUID("30000000-0000-4000-8000-000000001101")


class FakeDelivery:
    def __init__(self, *, authorized: bool = True) -> None:
        self.authorized = authorized
        self.requested_scope: tuple[UUID, UUID] | None = None

    def list_documents(self, *, tenant_id: UUID, knowledge_base_id: UUID):
        self.requested_scope = (tenant_id, knowledge_base_id)
        if not self.authorized:
            raise KnowledgeBaseAccessError("Knowledge base is unavailable.")
        return ()


class FakePublications:
    def __init__(self, generation_ids: tuple[UUID, ...]) -> None:
        self.generation_ids = generation_ids
        self.requested_scope: tuple[UUID, UUID] | None = None

    def published_generation_ids(
        self, *, tenant_id: UUID, knowledge_base_id: UUID
    ) -> tuple[UUID, ...]:
        self.requested_scope = (tenant_id, knowledge_base_id)
        return self.generation_ids


class FakeBackend:
    def __init__(self, *, exists: bool = True, error: Exception | None = None) -> None:
        self.exists = exists
        self.error = error
        self.requested_index: str | None = None

    def index_exists(self, index_name: str) -> bool:
        self.requested_index = index_name
        if self.error is not None:
            raise self.error
        return self.exists


def readiness(generation_ids: tuple[UUID, ...], backend: FakeBackend):
    delivery = FakeDelivery()
    publications = FakePublications(generation_ids)
    service = BM25ReadinessService(
        delivery,  # type: ignore[arg-type]
        publications,
        backend,
        index_name="uveriq-chunks-v1",
    )
    return service, delivery, publications


def test_bm25_is_not_ready_without_a_published_generation() -> None:
    backend = FakeBackend()
    service, delivery, publications = readiness((), backend)

    result = service.read(tenant_id=TENANT_ID, knowledge_base_id=KNOWLEDGE_BASE_ID)

    assert result == {
        "retrieval": {"bm25": False},
        "unavailable_reasons": {"retrieval": {"bm25": "index_not_ready"}},
    }
    assert delivery.requested_scope == (TENANT_ID, KNOWLEDGE_BASE_ID)
    assert publications.requested_scope == (TENANT_ID, KNOWLEDGE_BASE_ID)
    assert backend.requested_index is None


@pytest.mark.parametrize("backend", [FakeBackend(exists=False), FakeBackend(error=RuntimeError("secret"))])
def test_bm25_fails_closed_when_the_index_is_missing_or_unreachable(
    backend: FakeBackend,
) -> None:
    service, _, _ = readiness((GENERATION_ID,), backend)

    result = service.read(tenant_id=TENANT_ID, knowledge_base_id=KNOWLEDGE_BASE_ID)

    assert result == {
        "retrieval": {"bm25": False},
        "unavailable_reasons": {"retrieval": {"bm25": "provider_unhealthy"}},
    }
    assert "secret" not in str(result)


def test_bm25_is_ready_only_with_a_published_generation_and_present_index() -> None:
    backend = FakeBackend()
    service, _, _ = readiness((GENERATION_ID,), backend)

    result = service.read(tenant_id=TENANT_ID, knowledge_base_id=KNOWLEDGE_BASE_ID)

    assert result == {
        "retrieval": {"bm25": True},
        "unavailable_reasons": {"retrieval": {}},
    }
    assert backend.requested_index == "uveriq-chunks-v1"


def test_readiness_preserves_knowledge_base_authorization() -> None:
    service = BM25ReadinessService(
        FakeDelivery(authorized=False),  # type: ignore[arg-type]
        FakePublications((GENERATION_ID,)),
        FakeBackend(),
        index_name="uveriq-chunks-v1",
    )

    with pytest.raises(KnowledgeBaseAccessError):
        service.read(tenant_id=TENANT_ID, knowledge_base_id=KNOWLEDGE_BASE_ID)


class FakeRuntime:
    def __init__(self) -> None:
        self.requested_scope: tuple[UUID, UUID] | None = None

    def capabilities(self, *, tenant_id: UUID, knowledge_base_id: UUID):
        self.requested_scope = (tenant_id, knowledge_base_id)
        return {
            "retrieval": {"bm25": True},
            "unavailable_reasons": {"retrieval": {}},
        }


def capability_endpoint(app):
    return next(
        route.endpoint
        for route in app.routes
        if getattr(route, "path", None)
        == "/internal/v1/knowledge-bases/{knowledge_base_id}/capabilities"
    )


def test_internal_capability_endpoint_authenticates_and_forwards_scope() -> None:
    runtime = FakeRuntime()
    app = create_app(
        runtime=runtime,  # type: ignore[arg-type]
        object_store=SimpleNamespace(),  # type: ignore[arg-type]
        internal_token="internal-secret",
    )

    response = capability_endpoint(app)(
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        authorization="Bearer internal-secret",
        x_tenant_id=str(TENANT_ID),
    )

    assert response["retrieval"] == {"bm25": True}
    assert runtime.requested_scope == (TENANT_ID, KNOWLEDGE_BASE_ID)


def test_internal_capability_endpoint_rejects_invalid_credentials() -> None:
    runtime = FakeRuntime()
    app = create_app(
        runtime=runtime,  # type: ignore[arg-type]
        object_store=SimpleNamespace(),  # type: ignore[arg-type]
        internal_token="internal-secret",
    )

    with pytest.raises(HTTPException) as error:
        capability_endpoint(app)(
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            authorization="Bearer wrong-secret",
            x_tenant_id=str(TENANT_ID),
        )

    assert error.value.status_code == 401
    assert runtime.requested_scope is None


class FakeHybridPublications:
    def __init__(self, lexical_ids, vector_ids) -> None:
        self.lexical_ids = lexical_ids
        self.vector_ids = vector_ids
        self.requested_vector_backend: str | None = None

    def published_generation_ids(self, *, tenant_id: UUID, knowledge_base_id: UUID):
        return self.lexical_ids

    def published_vector_generation_ids(
        self, *, tenant_id: UUID, knowledge_base_id: UUID, backend: str
    ):
        self.requested_vector_backend = backend
        return self.vector_ids


def hybrid_readiness(
    *,
    lexical_ids=(GENERATION_ID,),
    vector_ids=(GENERATION_ID,),
    vector_backend=FakeBackend(),
    vector_index_name="uveriq-vectors-v1-abcdef",
    vector_backend_name="opensearch-vector:abcdef",
    rerank_configured=True,
):
    delivery = FakeDelivery()
    publications = FakeHybridPublications(lexical_ids, vector_ids)
    service = RetrievalReadinessService(
        delivery,
        publications,
        FakeBackend(),
        lexical_index_name="uveriq-chunks-v1",
        vector_backend=vector_backend,
        vector_index_name=vector_index_name,
        vector_backend_name=vector_backend_name,
        rerank_configured=rerank_configured,
    )
    return service, publications


def test_hybrid_readiness_reports_all_capabilities_when_ready() -> None:
    service, publications = hybrid_readiness()

    result = service.read(tenant_id=TENANT_ID, knowledge_base_id=KNOWLEDGE_BASE_ID)

    assert result == {
        "retrieval": {"bm25": True, "vector": True, "rerank": True},
        "unavailable_reasons": {"retrieval": {}},
    }
    assert publications.requested_vector_backend == "opensearch-vector:abcdef"


def test_hybrid_readiness_reports_vector_adapter_unavailable_without_backend() -> None:
    service, _ = hybrid_readiness(vector_backend=None, vector_index_name=None, vector_backend_name=None)

    result = service.read(tenant_id=TENANT_ID, knowledge_base_id=KNOWLEDGE_BASE_ID)

    assert result["retrieval"] == {"bm25": True, "vector": False, "rerank": False}
    assert result["unavailable_reasons"]["retrieval"]["vector"] == "adapter_unavailable"
    assert result["unavailable_reasons"]["retrieval"]["rerank"] == "adapter_unavailable"


def test_hybrid_readiness_reports_vector_index_not_ready_without_publication() -> None:
    service, _ = hybrid_readiness(vector_ids=())

    result = service.read(tenant_id=TENANT_ID, knowledge_base_id=KNOWLEDGE_BASE_ID)

    assert result["retrieval"] == {"bm25": True, "vector": False, "rerank": False}
    assert result["unavailable_reasons"]["retrieval"]["vector"] == "index_not_ready"
    assert result["unavailable_reasons"]["retrieval"]["rerank"] == "index_not_ready"


def test_hybrid_readiness_fails_closed_when_vector_index_missing() -> None:
    service, _ = hybrid_readiness(vector_backend=FakeBackend(exists=False))

    result = service.read(tenant_id=TENANT_ID, knowledge_base_id=KNOWLEDGE_BASE_ID)

    assert result["retrieval"]["vector"] is False
    assert result["unavailable_reasons"]["retrieval"]["vector"] == "provider_unhealthy"


def test_hybrid_readiness_rerank_is_unavailable_when_not_configured() -> None:
    service, _ = hybrid_readiness(rerank_configured=False)

    result = service.read(tenant_id=TENANT_ID, knowledge_base_id=KNOWLEDGE_BASE_ID)

    assert result["retrieval"]["vector"] is True
    assert result["retrieval"]["rerank"] is False
    assert result["unavailable_reasons"]["retrieval"]["rerank"] == "adapter_unavailable"
