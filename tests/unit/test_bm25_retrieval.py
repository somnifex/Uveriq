import json
from uuid import UUID, uuid4

import pytest

from pi_rag.opensearch_bm25 import OpenSearchBM25Backend
from pi_rag.retrieval import (
    BM25SearchService,
    IndexDocument,
    IndexGeneration,
    LexicalIndexService,
)

TENANT_ID = UUID("10000000-0000-0000-0000-000000000901")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000000901")
DOCUMENT_ID = UUID("00000000-0000-0000-0000-000000000910")
VERSION_ONE_ID = UUID("00000000-0000-0000-0000-000000000911")
VERSION_TWO_ID = UUID("00000000-0000-0000-0000-000000000912")
GENERATION_ONE_ID = UUID("00000000-0000-0000-0000-000000000913")
GENERATION_TWO_ID = UUID("00000000-0000-0000-0000-000000000914")


class FakePublicationRepository:
    def __init__(self, generation_ids: tuple[UUID, ...]) -> None:
        self.generation_ids = generation_ids
        self.requested_scope: tuple[UUID, UUID] | None = None

    def published_generation_ids(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
    ) -> tuple[UUID, ...]:
        self.requested_scope = (tenant_id, knowledge_base_id)
        return self.generation_ids


class FakeSearchBackend:
    def __init__(self) -> None:
        self.search_values: dict[str, object] | None = None

    def ensure_index(self, index_name: str) -> None:
        pass

    def upsert(self, index_name: str, documents: tuple[IndexDocument, ...]) -> None:
        pass

    def search(
        self,
        index_name: str,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        generation_ids: tuple[UUID, ...],
        query: str,
        limit: int,
    ) -> tuple[dict[str, object], ...]:
        self.search_values = {
            "index_name": index_name,
            "tenant_id": tenant_id,
            "knowledge_base_id": knowledge_base_id,
            "generation_ids": generation_ids,
            "query": query,
            "limit": limit,
        }
        return (
            {
                "document_id": str(DOCUMENT_ID),
                "document_version_id": str(VERSION_ONE_ID),
                "title": "Policy",
                "chunk_id": "00000000-0000-0000-0000-000000000915",
                "score": 3.0,
                "snippet": "best",
            },
            {
                "document_id": str(DOCUMENT_ID),
                "document_version_id": str(VERSION_TWO_ID),
                "title": "Policy",
                "chunk_id": "00000000-0000-0000-0000-000000000916",
                "score": 2.0,
                "snippet": "second",
            },
        )


def test_bm25_search_scopes_backend_to_published_generations() -> None:
    backend = FakeSearchBackend()
    publications = FakePublicationRepository((GENERATION_ONE_ID, GENERATION_TWO_ID))

    BM25SearchService(publications, backend).search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="retention",
    )

    assert publications.requested_scope == (TENANT_ID, KNOWLEDGE_BASE_ID)
    assert backend.search_values is not None
    assert backend.search_values["generation_ids"] == (GENERATION_ONE_ID, GENERATION_TWO_ID)


def test_bm25_hits_for_two_versions_of_one_document_are_never_merged() -> None:
    backend = FakeSearchBackend()
    publications = FakePublicationRepository((GENERATION_ONE_ID, GENERATION_TWO_ID))

    results = BM25SearchService(publications, backend).search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="retention",
    )

    assert [(result.document_id, result.document_version_id) for result in results] == [
        (DOCUMENT_ID, VERSION_ONE_ID),
        (DOCUMENT_ID, VERSION_TWO_ID),
    ]
    assert results[0].chunk_ids == (UUID("00000000-0000-0000-0000-000000000915"),)
    assert results[1].chunk_ids == (UUID("00000000-0000-0000-0000-000000000916"),)


def test_bm25_search_does_not_query_backend_without_a_published_generation() -> None:
    backend = FakeSearchBackend()

    results = BM25SearchService(FakePublicationRepository(()), backend).search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="retention",
    )

    assert results == ()
    assert backend.search_values is None


class RecordingTransport:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, bytes | None, str]] = []

    def request(self, method: str, url: str, body: bytes | None, content_type: str):
        self.calls.append((method, url, body, content_type))
        if method == "HEAD":
            return 404, b""
        if "_bulk" in url:
            return 200, b'{"errors":false}'
        return 200, b'{"acknowledged":true}'


class IndexStatusTransport:
    def __init__(self, status: int) -> None:
        self.status = status

    def request(self, method: str, url: str, body: bytes | None, content_type: str):
        assert method == "HEAD"
        return self.status, b""


def test_opensearch_index_readiness_requires_a_present_reachable_index() -> None:
    assert OpenSearchBM25Backend(
        "http://opensearch:9200", IndexStatusTransport(200)
    ).index_exists("pi-rag-chunks-v1") is True
    assert OpenSearchBM25Backend(
        "http://opensearch:9200", IndexStatusTransport(404)
    ).index_exists("pi-rag-chunks-v1") is False
    with pytest.raises(RuntimeError, match="status 503"):
        OpenSearchBM25Backend(
            "http://opensearch:9200", IndexStatusTransport(503)
        ).index_exists("pi-rag-chunks-v1")


def test_opensearch_uses_strict_mapping_and_deterministic_bulk_identity() -> None:
    transport = RecordingTransport()
    backend = OpenSearchBM25Backend("http://opensearch:9200", transport)
    backend.ensure_index("pi-rag-chunks-v1")
    generation_id, chunk_id = uuid4(), uuid4()
    document = IndexDocument(
        generation_id,
        chunk_id,
        None,
        uuid4(),
        uuid4(),
        uuid4(),
        uuid4(),
        TENANT_ID,
        KNOWLEDGE_BASE_ID,
        "Policy",
        "leaf",
        "Retain evidence",
        2,
    )
    backend.upsert("pi-rag-chunks-v1", (document,))

    mapping = json.loads(transport.calls[1][2])
    assert mapping["mappings"]["dynamic"] == "strict"
    bulk = transport.calls[2][2].decode("utf-8").splitlines()
    assert json.loads(bulk[0])["index"]["_id"] == f"{generation_id}:{chunk_id}"


def test_opensearch_search_filters_to_published_generation_ids() -> None:
    transport = RecordingTransport()
    backend = OpenSearchBM25Backend("http://opensearch:9200", transport)

    backend.search(
        "pi-rag-chunks-v1",
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        generation_ids=(GENERATION_ONE_ID, GENERATION_TWO_ID),
        query="retention",
        limit=10,
    )

    body = json.loads(transport.calls[-1][2])
    filters = body["query"]["bool"]["filter"]
    assert {"terms": {"generation_id": [str(GENERATION_ONE_ID), str(GENERATION_TWO_ID)]}} in filters


class FailingBackend(FakeSearchBackend):
    def upsert(self, index_name: str, documents: tuple[IndexDocument, ...]) -> None:
        raise RuntimeError("secret-bearing backend detail")


class RecordingRepository:
    def __init__(self) -> None:
        self.failed: tuple[UUID, str] | None = None
        self.generation = IndexGeneration(uuid4(), "index", "building", ())

    def prepare(self, **values: object) -> IndexGeneration:
        return self.generation

    def succeed(self, generation_id: UUID, item_count: int) -> None:
        raise AssertionError("failed indexing cannot succeed")

    def fail(self, generation_id: UUID, error_code: str) -> None:
        self.failed = (generation_id, error_code)


def test_index_failure_persists_only_safe_error_code() -> None:
    repository = RecordingRepository()
    with pytest.raises(RuntimeError, match="secret-bearing"):
        LexicalIndexService(repository, FailingBackend()).index(
            tenant_id=TENANT_ID,
            projection_id=uuid4(),
            build_key="failure-fixture",
        )
    assert repository.failed == (repository.generation.id, "backend_failure")


def test_ready_build_retry_does_not_rewrite_backend() -> None:
    repository = RecordingRepository()
    repository.generation = IndexGeneration(uuid4(), "index", "ready", ())

    generation = LexicalIndexService(repository, FailingBackend()).index(
        tenant_id=TENANT_ID,
        projection_id=uuid4(),
        build_key="ready-fixture",
    )

    assert generation.id == repository.generation.id
    assert repository.failed is None


def test_index_build_key_is_required() -> None:
    with pytest.raises(ValueError, match="build key"):
        LexicalIndexService(RecordingRepository(), FailingBackend()).index(
            tenant_id=TENANT_ID,
            projection_id=uuid4(),
            build_key="",
        )
