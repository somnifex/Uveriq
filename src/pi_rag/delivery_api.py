from __future__ import annotations

import hashlib
import os
import json
import secrets
import time
from dataclasses import replace
from dataclasses import asdict
from datetime import datetime
from typing import Protocol
from urllib.parse import quote
from uuid import UUID

from fastapi import FastAPI, Header, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field

from pi_rag.chunking import ProjectionService, StructureAwareChunker
from pi_rag.chunking_postgres import PostgresProjectionRepository
from pi_rag.chunk_preview import ChunkPreviewService
from pi_rag.chunk_preview_postgres import PostgresChunkPreviewRepository
from pi_rag.delivery import DeliveryCoordinator, DeliveryDocument
from pi_rag.delivery_graph import DeliveryGraphIndexer, PostgresGraphEvidenceLoader
from pi_rag.delivery_postgres import PostgresDeliveryRepository
from pi_rag.domain import SearchRoute, SearchTraceStep, TraceStatus, search_response_to_wire
from pi_rag.evidence import EvidenceResponseAssembler
from pi_rag.evidence_postgres import PostgresEvidenceRepository
from pi_rag.graph import GraphIndexService, GraphProcessorIdentity, GraphSearchService
from pi_rag.graph_age import ApacheAgeGraphBackend
from pi_rag.graph_extractor import LLMGraphExtractor
from pi_rag.graph_postgres import PostgresGraphRepository
from pi_rag.ingestion import (
    CanonicalizationService,
    DoclingParser,
    KnowledgeBaseAccessError,
    MarkdownParser,
    ParserRegistry,
    PlainTextParser,
    RetainSourceCommand,
    SourceRetentionService,
)
from pi_rag.ingestion.canonical_postgres import PostgresCanonicalRepository
from pi_rag.ingestion.postgres import PostgresSourceIngestionRepository
from pi_rag.opensearch_bm25 import OpenSearchBM25Backend, OpenSearchVectorBackend
from pi_rag.profiles import DefaultProfileRouter, ProfileService
from pi_rag.profiles_postgres import PostgresProfileRepository
from pi_rag.providers import HttpEmbeddingProvider, HttpLLMProvider, HttpRerankProvider
from pi_rag.retrieval import BM25SearchService, DocumentCandidate, LexicalIndexService
from pi_rag.retrieval_postgres import (
    PostgresIndexGenerationRepository,
    PostgresPublicationRepository,
)
from pi_rag.storage import ObjectStore
from pi_rag.storage.s3 import S3ObjectStore
from pi_rag.vector_postgres import PostgresVectorRepository
from pi_rag.vector_retrieval import (
    EmbeddingIdentity,
    HybridSearchService,
    VectorIndexService,
    VectorSearchService,
    embedding_backend,
    embedding_index_name,
)
from pi_rag.async_util import run_coroutine


class DeliveryRuntime(Protocol):
    def deliver(self, command: RetainSourceCommand): ...
    def list_documents(self, *, tenant_id: UUID, knowledge_base_id: UUID): ...
    def get_job(self, *, tenant_id: UUID, job_id: UUID): ...
    def source_for_download(self, *, tenant_id: UUID, source_file_id: UUID): ...
    def search(self, *, tenant_id: UUID, knowledge_base_id: UUID, query: str, limit: int): ...
    def preview(self, *, tenant_id: UUID, projection_id: UUID): ...
    def candidates(self, *, tenant_id: UUID, knowledge_base_id: UUID, query: str, limit: int): ...
    def evidence(self, *, tenant_id: UUID, knowledge_base_id: UUID, chunk_ids: tuple[UUID, ...]): ...
    def assemble(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        query: str,
        candidates: tuple[DocumentCandidate, ...],
        request_id: str | None,
    ): ...
    def capabilities(self, *, tenant_id: UUID, knowledge_base_id: UUID): ...
    def graph_search(
        self, *, tenant_id: UUID, knowledge_base_id: UUID, query: str, max_hops: int, limit: int
    ): ...


class PublicationReadinessRepository(Protocol):
    def published_generation_ids(
        self, *, tenant_id: UUID, knowledge_base_id: UUID
    ) -> tuple[UUID, ...]: ...

    def published_vector_generation_ids(
        self, *, tenant_id: UUID, knowledge_base_id: UUID, backend: str
    ) -> tuple[UUID, ...]: ...


class LexicalReadinessBackend(Protocol):
    def index_exists(self, index_name: str) -> bool: ...


class BM25ReadinessService:
    def __init__(
        self,
        delivery: DeliveryCoordinator,
        publications: PublicationReadinessRepository,
        backend: LexicalReadinessBackend,
        *,
        index_name: str,
    ) -> None:
        self._delivery = delivery
        self._publications = publications
        self._backend = backend
        self._index_name = index_name

    def read(self, *, tenant_id: UUID, knowledge_base_id: UUID) -> dict[str, object]:
        self._delivery.list_documents(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
        )
        generation_ids = self._publications.published_generation_ids(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
        )
        if not generation_ids:
            return _bm25_capability(False, "index_not_ready")
        try:
            if not self._backend.index_exists(self._index_name):
                return _bm25_capability(False, "provider_unhealthy")
        except Exception:
            return _bm25_capability(False, "provider_unhealthy")
        return _bm25_capability(True)


def _bm25_capability(ready: bool, reason: str | None = None) -> dict[str, object]:
    reasons = {} if reason is None else {"bm25": reason}
    return {
        "retrieval": {"bm25": ready},
        "unavailable_reasons": {"retrieval": reasons},
    }


class RetrievalReadinessService:
    def __init__(
        self,
        delivery: DeliveryCoordinator,
        publications: PublicationReadinessRepository,
        lexical_backend: LexicalReadinessBackend,
        *,
        lexical_index_name: str,
        vector_backend: LexicalReadinessBackend | None = None,
        vector_index_name: str | None = None,
        vector_backend_name: str | None = None,
        rerank_configured: bool = False,
    ) -> None:
        self._delivery = delivery
        self._publications = publications
        self._lexical_backend = lexical_backend
        self._lexical_index_name = lexical_index_name
        self._vector_backend = vector_backend
        self._vector_index_name = vector_index_name
        self._vector_backend_name = vector_backend_name
        self._rerank_configured = rerank_configured

    def read(self, *, tenant_id: UUID, knowledge_base_id: UUID) -> dict[str, object]:
        self._delivery.list_documents(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
        )
        bm25, bm25_reason = self._bm25_ready(tenant_id, knowledge_base_id)
        vector, vector_reason = self._vector_ready(tenant_id, knowledge_base_id)
        rerank, rerank_reason = self._rerank_ready(vector, vector_reason)
        reasons: dict[str, str] = {}
        if bm25_reason is not None:
            reasons["bm25"] = bm25_reason
        if vector_reason is not None:
            reasons["vector"] = vector_reason
        if rerank_reason is not None:
            reasons["rerank"] = rerank_reason
        return {
            "retrieval": {"bm25": bm25, "vector": vector, "rerank": rerank},
            "unavailable_reasons": {"retrieval": reasons},
        }

    def _bm25_ready(
        self, tenant_id: UUID, knowledge_base_id: UUID
    ) -> tuple[bool, str | None]:
        generation_ids = self._publications.published_generation_ids(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
        )
        if not generation_ids:
            return False, "index_not_ready"
        try:
            if not self._lexical_backend.index_exists(self._lexical_index_name):
                return False, "provider_unhealthy"
        except Exception:
            return False, "provider_unhealthy"
        return True, None

    def _vector_ready(
        self, tenant_id: UUID, knowledge_base_id: UUID
    ) -> tuple[bool, str | None]:
        if (
            self._vector_backend is None
            or self._vector_index_name is None
            or self._vector_backend_name is None
        ):
            return False, "adapter_unavailable"
        generation_ids = self._publications.published_vector_generation_ids(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            backend=self._vector_backend_name,
        )
        if not generation_ids:
            return False, "index_not_ready"
        try:
            if not self._vector_backend.index_exists(self._vector_index_name):
                return False, "provider_unhealthy"
        except Exception:
            return False, "provider_unhealthy"
        return True, None

    def _rerank_ready(
        self, vector: bool, vector_reason: str | None
    ) -> tuple[bool, str | None]:
        if not self._rerank_configured:
            return False, "adapter_unavailable"
        if not vector:
            return False, vector_reason or "index_not_ready"
        return True, None


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4_000)
    limit: int = Field(default=10, ge=1, le=100)


class EvidenceRequest(BaseModel):
    chunk_ids: list[UUID] = Field(min_length=1, max_length=20)


class GraphSearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    max_hops: int = Field(default=2, ge=1, le=2)
    limit: int = Field(default=20, ge=1, le=50)


class AssembleCandidateRequest(BaseModel):
    document_id: UUID
    document_version_id: UUID
    title: str
    score: float
    chunk_ids: list[UUID] = Field(min_length=1, max_length=20)
    snippet: str


class AssembleRequest(BaseModel):
    query: str = Field(min_length=1, max_length=4_000)
    candidates: list[AssembleCandidateRequest] = Field(min_length=1, max_length=100)
    request_id: str | None = Field(default=None, max_length=100)


def _document_candidate(value: AssembleCandidateRequest) -> DocumentCandidate:
    return DocumentCandidate(
        document_id=value.document_id,
        document_version_id=value.document_version_id,
        title=value.title,
        score=value.score,
        chunk_ids=tuple(value.chunk_ids),
        snippet=value.snippet,
    )


class RuntimeFacade:
    def __init__(
        self,
        delivery: DeliveryCoordinator,
        search: BM25SearchService,
        evidence: EvidenceResponseAssembler,
        preview: ChunkPreviewService,
        readiness: RetrievalReadinessService,
        hybrid: HybridSearchService | None = None,
        graph_search: GraphSearchService | None = None,
    ) -> None:
        self._delivery = delivery
        self._search = search
        self._evidence = evidence
        self._preview = preview
        self._readiness = readiness
        self._hybrid = hybrid
        self._graph_search = graph_search

    def __getattr__(self, name: str):
        return getattr(self._delivery, name)

    def _retrieve(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        query: str,
        limit: int,
    ) -> tuple[tuple[SearchTraceStep, ...], tuple[str, ...], tuple[DocumentCandidate, ...]]:
        if self._hybrid is None:
            candidates = self._search.search(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                query=query,
                limit=limit,
            )
            return (
                (
                    SearchTraceStep(
                        "bm25_search",
                        TraceStatus.SUCCEEDED,
                        0,
                        len(candidates),
                        f"limit={limit}",
                    ),
                ),
                (),
                candidates,
            )
        try:
            outcome = run_coroutine(
                self._hybrid.search_traced(
                    tenant_id=tenant_id,
                    knowledge_base_id=knowledge_base_id,
                    query=query,
                    limit=limit,
                )
            )
        except Exception:
            candidates = self._search.search(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                query=query,
                limit=limit,
            )
            return (
                (
                    SearchTraceStep(
                        "bm25_search",
                        TraceStatus.DEGRADED,
                        0,
                        len(candidates),
                        "hybrid retrieval degraded to bm25",
                    ),
                ),
                ("hybrid_retrieval_degraded",),
                candidates,
            )
        steps = (
            SearchTraceStep(
                "bm25_search",
                TraceStatus.SUCCEEDED,
                outcome.lexical_ms,
                outcome.lexical_count,
                f"limit={limit}",
            ),
            SearchTraceStep(
                "vector_search",
                TraceStatus.SUCCEEDED,
                outcome.vector_ms,
                outcome.vector_count,
                f"limit={limit}",
            ),
            SearchTraceStep(
                "rrf_fusion",
                TraceStatus.SUCCEEDED,
                outcome.fusion_ms,
                outcome.fused_count,
                f"limit={limit}",
            ),
        )
        if outcome.reranked:
            steps = (
                *steps,
                SearchTraceStep(
                    "rerank",
                    TraceStatus.SUCCEEDED,
                    outcome.rerank_ms,
                    len(outcome.candidates),
                    f"limit={limit}",
                ),
            )
        return steps, (), outcome.candidates

    def search(
        self, *, tenant_id: UUID, knowledge_base_id: UUID, query: str, limit: int
    ):
        started = time.monotonic()
        self._delivery.list_documents(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
        )
        steps, warnings, candidates = self._retrieve(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            query=query,
            limit=limit,
        )
        response = self._evidence.assemble(
            query=query,
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            candidates=candidates,
            route=SearchRoute.FAST,
        )
        total_ms = max(0, int((time.monotonic() - started) * 1000))
        return replace(
            response,
            meta=replace(
                response.meta,
                duration_ms=total_ms,
                warnings=(*warnings, *response.meta.warnings),
                trace=(*steps, *response.meta.trace),
            ),
        )

    def preview(self, *, tenant_id: UUID, projection_id: UUID):
        return self._preview.read(tenant_id=tenant_id, projection_id=projection_id)

    def candidates(
        self, *, tenant_id: UUID, knowledge_base_id: UUID, query: str, limit: int
    ):
        self._delivery.list_documents(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
        )
        _steps, _warnings, candidates = self._retrieve(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            query=query,
            limit=limit,
        )
        return candidates

    def evidence(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        chunk_ids: tuple[UUID, ...],
    ):
        return self._evidence.resolve(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            chunk_ids=chunk_ids,
        )

    def assemble(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        query: str,
        candidates: tuple[DocumentCandidate, ...],
        request_id: str | None = None,
    ):
        self._delivery.list_documents(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
        )
        return self._evidence.assemble(
            query=query,
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            candidates=candidates,
            route=SearchRoute.FAST,
            request_id=request_id,
        )

    def capabilities(self, *, tenant_id: UUID, knowledge_base_id: UUID):
        return self._readiness.read(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
        )

    def graph_search(
        self, *, tenant_id: UUID, knowledge_base_id: UUID, query: str, max_hops: int, limit: int
    ):
        if self._graph_search is None:
            raise KnowledgeBaseAccessError("Graph search is unavailable.")
        self._delivery.list_documents(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
        )
        return self._graph_search.search(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            query=query,
            max_hops=max_hops,
            limit=limit,
        )


def _json_value(value: object) -> object:
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat().replace("+00:00", "Z")
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


def _record(value: object) -> dict[str, object]:
    return {key: _json_value(item) for key, item in asdict(value).items()}


def _document(value: DeliveryDocument) -> dict[str, object]:
    return _record(value)


def _embedding_from_env() -> tuple[HttpEmbeddingProvider, EmbeddingIdentity] | None:
    names = (
        "EMBEDDING_BASE_URL",
        "EMBEDDING_API_KEY",
        "EMBEDDING_MODEL",
        "EMBEDDING_MODEL_VERSION",
        "EMBEDDING_DIMENSIONS",
    )
    values = [os.getenv(name) for name in names]
    if not any(values):
        return None
    if any(value is None or not value.strip() for value in values):
        return None
    try:
        dimensions = int(values[4].strip())
        if dimensions < 1:
            raise ValueError
    except ValueError:
        return None
    identity = EmbeddingIdentity(
        "openai-compatible",
        values[2].strip(),
        values[3].strip(),
        dimensions,
    )
    provider = HttpEmbeddingProvider(
        values[0].strip(),
        values[1].strip(),
        values[2].strip(),
        dimensions,
    )
    return provider, identity


def _rerank_from_env() -> HttpRerankProvider | None:
    names = ("RERANK_BASE_URL", "RERANK_API_KEY", "RERANK_MODEL")
    values = [os.getenv(name) for name in names]
    if not any(values):
        return None
    if any(value is None or not value.strip() for value in values):
        return None
    return HttpRerankProvider(values[0].strip(), values[1].strip(), values[2].strip())


def _graph_indexer_from_env(database_url: str) -> DeliveryGraphIndexer | None:
    names = ("LLM_BASE_URL", "LLM_API_KEY", "LLM_MODEL")
    values = [os.getenv(name) for name in names]
    if not any(values):
        return None
    if any(value is None or not value.strip() for value in values):
        return None
    provider = HttpLLMProvider(values[0].strip(), values[1].strip(), values[2].strip())
    configuration = {
        "provider": "openai-compatible",
        "model": values[2].strip(),
        "max_output_tokens": 1500,
    }
    configuration_sha256 = hashlib.sha256(
        json.dumps(configuration, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    processor = GraphProcessorIdentity(
        "openai-compatible",
        values[2].strip(),
        os.getenv("LLM_MODEL_VERSION", "1"),
        configuration_sha256,
    )
    return DeliveryGraphIndexer(
        evidence_loader=PostgresGraphEvidenceLoader(
            database_url, PostgresEvidenceRepository(database_url)
        ),
        extractor=LLMGraphExtractor(provider=provider, processor=processor),
        index_service=GraphIndexService(
            PostgresGraphRepository(database_url), ApacheAgeGraphBackend(database_url)
        ),
    )


def build_runtime() -> tuple[RuntimeFacade, ObjectStore]:
    required = (
        "DATABASE_URL",
        "OPENSEARCH_URL",
        "OBJECT_STORAGE_ENDPOINT",
        "OBJECT_STORAGE_ACCESS_KEY",
        "OBJECT_STORAGE_SECRET_KEY",
        "OBJECT_STORAGE_BUCKET",
    )
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError("Delivery runtime configuration is incomplete.")
    database_url = os.environ["DATABASE_URL"]
    object_store = S3ObjectStore(
        endpoint_url=os.environ["OBJECT_STORAGE_ENDPOINT"],
        access_key=os.environ["OBJECT_STORAGE_ACCESS_KEY"],
        secret_key=os.environ["OBJECT_STORAGE_SECRET_KEY"],
        bucket=os.environ["OBJECT_STORAGE_BUCKET"],
    )
    registry = ParserRegistry(
        (
            PlainTextParser(),
            MarkdownParser(),
            DoclingParser("application/pdf"),
            DoclingParser(
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            ),
            DoclingParser(
                "application/vnd.openxmlformats-officedocument.presentationml.presentation"
            ),
            DoclingParser("text/html"),
        )
    )
    repository = PostgresDeliveryRepository(database_url)
    backend = OpenSearchBM25Backend(os.environ["OPENSEARCH_URL"])
    vector_backend = OpenSearchVectorBackend(os.environ["OPENSEARCH_URL"])
    publications = PostgresPublicationRepository(database_url)
    embedding = _embedding_from_env()
    vector_indexer = None
    vector_search = None
    if embedding is not None:
        provider, identity = embedding
        vector_indexer = VectorIndexService(
            PostgresVectorRepository(database_url),
            vector_backend,
            provider,
            identity,
        )
        vector_search = VectorSearchService(publications, vector_backend, provider, identity)
    reranker = _rerank_from_env()
    graph_indexer = _graph_indexer_from_env(database_url)
    coordinator = DeliveryCoordinator(
        sources=SourceRetentionService(
            object_store,
            PostgresSourceIngestionRepository(database_url),
        ),
        canonicalizer=CanonicalizationService(
            object_store,
            PostgresCanonicalRepository(database_url),
            registry,
        ),
        profiler=ProfileService(PostgresProfileRepository(database_url)),
        projector=ProjectionService(
            PostgresProjectionRepository(database_url),
            StructureAwareChunker(),
        ),
        indexer=LexicalIndexService(
            PostgresIndexGenerationRepository(database_url),
            backend,
        ),
        vector_indexer=vector_indexer,
        profile_router=DefaultProfileRouter(),
        graph_indexer=graph_indexer,
        repository=repository,
    )
    lexical = BM25SearchService(publications, backend)
    hybrid = None
    if vector_search is not None:
        hybrid = HybridSearchService(lexical, vector_search, reranker)
    if embedding is not None:
        _provider, identity = embedding
        readiness = RetrievalReadinessService(
            coordinator,
            publications,
            backend,
            lexical_index_name=PostgresIndexGenerationRepository.index_name,
            vector_backend=vector_backend,
            vector_index_name=embedding_index_name(identity),
            vector_backend_name=embedding_backend(identity),
            rerank_configured=reranker is not None,
        )
    else:
        readiness = RetrievalReadinessService(
            coordinator,
            publications,
            backend,
            lexical_index_name=PostgresIndexGenerationRepository.index_name,
            rerank_configured=False,
        )
    graph_repository = PostgresGraphRepository(database_url)
    graph_backend = ApacheAgeGraphBackend(database_url)
    graph_search = GraphSearchService(graph_repository, graph_backend)
    return (
        RuntimeFacade(
            coordinator,
            lexical,
            EvidenceResponseAssembler(PostgresEvidenceRepository(database_url)),
            ChunkPreviewService(PostgresChunkPreviewRepository(database_url)),
            readiness,
            hybrid,
            graph_search,
        ),
        object_store,
    )


def create_app(
    runtime: DeliveryRuntime | None = None,
    object_store: ObjectStore | None = None,
    *,
    internal_token: str | None = None,
) -> FastAPI:
    if runtime is None or object_store is None:
        built_runtime, built_store = build_runtime()
        runtime = runtime or built_runtime
        object_store = object_store or built_store
    expected_token = internal_token if internal_token is not None else os.getenv("INTERNAL_SERVICE_TOKEN", "")
    app = FastAPI(title="Pi RAG Internal Delivery", docs_url=None, redoc_url=None)

    def authorize(authorization: str | None, tenant_id: str | None) -> UUID:
        if not expected_token:
            raise HTTPException(status_code=503, detail="Internal authentication is unavailable.")
        prefix = "Bearer "
        candidate = authorization[len(prefix) :] if authorization and authorization.startswith(prefix) else ""
        if not candidate or not secrets.compare_digest(candidate, expected_token):
            raise HTTPException(status_code=401, detail="Invalid internal credentials.")
        try:
            return UUID(tenant_id or "")
        except ValueError:
            raise HTTPException(status_code=400, detail="Tenant scope is invalid.") from None

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ready"}

    @app.post("/internal/v1/knowledge-bases/{knowledge_base_id}/documents")
    async def upload(
        knowledge_base_id: UUID,
        request: Request,
        external_key: str = Query(min_length=1, max_length=300),
        title: str = Query(min_length=1, max_length=500),
        filename: str = Query(min_length=1, max_length=500),
        authorization: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> Response:
        tenant_id = authorize(authorization, x_tenant_id)
        content = await request.body()
        media_type = request.headers.get("content-type", "application/octet-stream").partition(";")[0]
        try:
            outcome = runtime.deliver(
                RetainSourceCommand(
                    tenant_id=tenant_id,
                    knowledge_base_id=knowledge_base_id,
                    external_key=external_key,
                    title=title,
                    original_filename=filename,
                    media_type=media_type,
                    content=content,
                )
            )
        except (KnowledgeBaseAccessError, LookupError):
            raise HTTPException(status_code=404, detail="Knowledge base is unavailable.") from None
        except ValueError as error:
            raise HTTPException(status_code=400, detail=str(error)) from None
        status_code = 201 if outcome.created else 200
        return Response(
            content=json.dumps(_document(outcome.document)),
            status_code=status_code,
            media_type="application/json",
        )

    @app.get("/internal/v1/knowledge-bases/{knowledge_base_id}/documents")
    def list_documents(
        knowledge_base_id: UUID,
        authorization: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, object]:
        tenant_id = authorize(authorization, x_tenant_id)
        try:
            items = runtime.list_documents(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
            )
        except KnowledgeBaseAccessError:
            raise HTTPException(status_code=404, detail="Knowledge base is unavailable.") from None
        return {"items": [_document(item) for item in items]}

    @app.get("/internal/v1/knowledge-bases/{knowledge_base_id}/capabilities")
    def capabilities(
        knowledge_base_id: UUID,
        authorization: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, object]:
        tenant_id = authorize(authorization, x_tenant_id)
        try:
            return runtime.capabilities(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
            )
        except KnowledgeBaseAccessError:
            raise HTTPException(status_code=404, detail="Knowledge base is unavailable.") from None

    @app.get("/internal/v1/jobs/{job_id}")
    def get_job(
        job_id: UUID,
        authorization: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, object]:
        tenant_id = authorize(authorization, x_tenant_id)
        try:
            return _record(runtime.get_job(tenant_id=tenant_id, job_id=job_id))
        except KnowledgeBaseAccessError:
            raise HTTPException(status_code=404, detail="Ingestion job is unavailable.") from None

    @app.get("/internal/v1/source-files/{source_file_id}")
    def download_source(
        source_file_id: UUID,
        authorization: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> Response:
        tenant_id = authorize(authorization, x_tenant_id)
        try:
            source = runtime.source_for_download(
                tenant_id=tenant_id,
                source_file_id=source_file_id,
            )
            content = object_store.get_immutable(
                key=source.object_key,
                checksum_sha256=source.checksum_sha256,
            )
        except KnowledgeBaseAccessError:
            raise HTTPException(status_code=404, detail="Source file is unavailable.") from None
        disposition = f"attachment; filename*=UTF-8''{quote(source.filename)}"
        return Response(
            content=content,
            media_type=source.media_type,
            headers={"Content-Disposition": disposition},
        )

    @app.post("/internal/v1/knowledge-bases/{knowledge_base_id}/search")
    def search(
        knowledge_base_id: UUID,
        payload: SearchRequest,
        authorization: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, object]:
        tenant_id = authorize(authorization, x_tenant_id)
        try:
            response = runtime.search(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                query=payload.query,
                limit=payload.limit,
            )
        except KnowledgeBaseAccessError:
            raise HTTPException(status_code=404, detail="Knowledge base is unavailable.") from None
        return search_response_to_wire(response)

    @app.post("/internal/v1/knowledge-bases/{knowledge_base_id}/search/assemble")
    def assemble(
        knowledge_base_id: UUID,
        payload: AssembleRequest,
        authorization: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, object]:
        tenant_id = authorize(authorization, x_tenant_id)
        try:
            response = runtime.assemble(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                query=payload.query,
                candidates=tuple(_document_candidate(item) for item in payload.candidates),
                request_id=payload.request_id,
            )
        except KnowledgeBaseAccessError:
            raise HTTPException(status_code=404, detail="Knowledge base is unavailable.") from None
        return search_response_to_wire(response)

    @app.get("/internal/v1/projections/{projection_id}/chunks")
    def preview(
        projection_id: UUID,
        authorization: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, object]:
        tenant_id = authorize(authorization, x_tenant_id)
        try:
            value = runtime.preview(tenant_id=tenant_id, projection_id=projection_id)
        except KnowledgeBaseAccessError:
            raise HTTPException(status_code=404, detail="Chunk projection is unavailable.") from None
        payload = asdict(value)
        return _json_value(payload)  # type: ignore[return-value]

    @app.post("/internal/v1/knowledge-bases/{knowledge_base_id}/tools/candidates")
    def candidates(
        knowledge_base_id: UUID,
        payload: SearchRequest,
        authorization: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, object]:
        tenant_id = authorize(authorization, x_tenant_id)
        try:
            items = runtime.candidates(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                query=payload.query,
                limit=payload.limit,
            )
        except KnowledgeBaseAccessError:
            raise HTTPException(status_code=404, detail="Knowledge base is unavailable.") from None
        return {"items": [_json_value(asdict(item)) for item in items]}

    @app.post("/internal/v1/knowledge-bases/{knowledge_base_id}/tools/evidence")
    def evidence(
        knowledge_base_id: UUID,
        payload: EvidenceRequest,
        authorization: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, object]:
        tenant_id = authorize(authorization, x_tenant_id)
        try:
            items = runtime.evidence(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                chunk_ids=tuple(payload.chunk_ids),
            )
        except KnowledgeBaseAccessError:
            raise HTTPException(status_code=404, detail="Evidence is unavailable.") from None
        return {"items": [_json_value(asdict(item)) for item in items]}

    @app.post("/internal/v1/knowledge-bases/{knowledge_base_id}/tools/graph")
    def graph_search(
        knowledge_base_id: UUID,
        payload: GraphSearchRequest,
        authorization: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ) -> dict[str, object]:
        tenant_id = authorize(authorization, x_tenant_id)
        try:
            items = runtime.graph_search(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                query=payload.query,
                max_hops=payload.max_hops,
                limit=payload.limit,
            )
        except KnowledgeBaseAccessError:
            raise HTTPException(status_code=404, detail="Graph search is unavailable.") from None
        return {"items": [_json_value(asdict(item)) for item in items]}

    return app
