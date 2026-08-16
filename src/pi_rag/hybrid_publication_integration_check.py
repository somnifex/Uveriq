from __future__ import annotations

import asyncio
from uuid import UUID

import psycopg

from pi_rag.chunking import ProjectionService, StructureAwareChunker
from pi_rag.chunking_postgres import PostgresProjectionRepository
from pi_rag.delivery import DeliveryCoordinator
from pi_rag.delivery_postgres import PostgresDeliveryRepository
from pi_rag.domain import ChunkingStrategy
from pi_rag.ingestion import (
    CanonicalizationService,
    ParserRegistry,
    PlainTextParser,
    RetainSourceCommand,
    SourceRetentionService,
)
from pi_rag.ingestion.canonical_postgres import PostgresCanonicalRepository
from pi_rag.ingestion.integration_check import create_bucket, require_environment
from pi_rag.ingestion.postgres import PostgresSourceIngestionRepository
from pi_rag.opensearch_bm25 import OpenSearchBM25Backend, OpenSearchVectorBackend
from pi_rag.profiles import ProfileService, ProfileSpec
from pi_rag.profiles_postgres import PostgresProfileRepository
from pi_rag.providers import EmbeddingRequest, EmbeddingResult
from pi_rag.retrieval import BM25SearchService, LexicalIndexService
from pi_rag.retrieval_postgres import (
    PostgresIndexGenerationRepository,
    PostgresPublicationRepository,
)
from pi_rag.storage import S3ObjectStore
from pi_rag.vector_postgres import PostgresVectorRepository
from pi_rag.vector_retrieval import (
    EmbeddingIdentity,
    HybridSearchService,
    VectorIndexService,
    VectorSearchService,
    embedding_backend,
)

TENANT_ID = UUID("10000000-0000-0000-0000-000000002101")
OTHER_TENANT_ID = UUID("10000000-0000-0000-0000-000000002199")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000002101")
IDENTITY = EmbeddingIdentity("fixture", "fixture-embedding", "1", 4)

V1_ONLY = "legacyquasar"
V2_ONLY = "freshnebula"
SHARED = "sharedsignal"


class DeterministicEmbeddingProvider:
    def __init__(self) -> None:
        self.calls = 0

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResult:
        self.calls += 1
        vectors = []
        for text in request.texts:
            normalized = text.lower()
            vectors.append(
                (
                    1.0 if "canonical" in normalized or "evidence" in normalized else 0.0,
                    1.0 if "rebuildable" in normalized or "index" in normalized else 0.0,
                    1.0 if "citation" in normalized else 0.0,
                    0.1,
                )
            )
        return EmbeddingResult(tuple(vectors), IDENTITY.model)


def command(content: bytes) -> RetainSourceCommand:
    return RetainSourceCommand(
        TENANT_ID,
        KNOWLEDGE_BASE_ID,
        "hybrid-publication-policy",
        "Hybrid Publication Policy",
        "hybrid-publication.txt",
        "text/plain",
        content,
    )


def main() -> None:
    database_url = require_environment("DATABASE_URL")
    opensearch_url = require_environment("OPENSEARCH_URL")
    endpoint = require_environment("OBJECT_STORAGE_ENDPOINT")
    access_key = require_environment("OBJECT_STORAGE_ACCESS_KEY")
    secret_key = require_environment("OBJECT_STORAGE_SECRET_KEY")
    bucket = require_environment("OBJECT_STORAGE_BUCKET")
    create_bucket(endpoint, access_key, secret_key, bucket)

    with psycopg.connect(database_url) as connection:
        connection.execute(
            "insert into knowledge_bases (id, tenant_id, slug, name) values (%s, %s, 'hybrid-publication', 'Hybrid Publication')",
            (KNOWLEDGE_BASE_ID, TENANT_ID),
        )

    store = S3ObjectStore(
        endpoint_url=endpoint,
        access_key=access_key,
        secret_key=secret_key,
        bucket=bucket,
    )
    lexical_backend = OpenSearchBM25Backend(opensearch_url)
    vector_backend = OpenSearchVectorBackend(opensearch_url)
    publications = PostgresPublicationRepository(database_url)
    delivery_repository = PostgresDeliveryRepository(database_url)
    coordinator = DeliveryCoordinator(
        sources=SourceRetentionService(store, PostgresSourceIngestionRepository(database_url)),
        canonicalizer=CanonicalizationService(
            store,
            PostgresCanonicalRepository(database_url),
            ParserRegistry((PlainTextParser(),)),
        ),
        profiler=ProfileService(PostgresProfileRepository(database_url)),
        projector=ProjectionService(
            PostgresProjectionRepository(database_url),
            StructureAwareChunker(),
        ),
        indexer=LexicalIndexService(PostgresIndexGenerationRepository(database_url), lexical_backend),
        vector_indexer=VectorIndexService(
            PostgresVectorRepository(database_url),
            vector_backend,
            DeterministicEmbeddingProvider(),
            IDENTITY,
        ),
        repository=delivery_repository,
    )
    vector_search = VectorSearchService(
        publications,
        vector_backend,
        DeterministicEmbeddingProvider(),
        IDENTITY,
    )
    hybrid = HybridSearchService(BM25SearchService(publications, lexical_backend), vector_search)

    def published(document_id: UUID) -> tuple[UUID, UUID, UUID | None]:
        with psycopg.connect(database_url) as connection:
            return connection.execute(
                """
                select document_version_id, lexical_generation_id, vector_generation_id
                from document_publications where document_id = %s
                """,
                (document_id,),
            ).fetchone()

    def published_vectors() -> tuple[UUID, ...]:
        return publications.published_vector_generation_ids(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            backend=embedding_backend(IDENTITY),
        )

    def hybrid_search(query: str):
        return asyncio.run(
            hybrid.search(
                tenant_id=TENANT_ID,
                knowledge_base_id=KNOWLEDGE_BASE_ID,
                query=query,
                limit=10,
            )
        )

    v1 = coordinator.deliver(command(f"{SHARED} governs retention. {V1_ONLY} applies.".encode()))
    assert v1.document.status == "ready"
    document_id = v1.document.document_id
    v1_version_id = v1.document.document_version_id
    v1_publication = published(document_id)
    assert v1_publication[0] == v1_version_id
    assert v1_publication[1] is not None and v1_publication[2] is not None
    assert published_vectors() == (v1_publication[2],)

    v1_results = hybrid_search(SHARED)
    assert len(v1_results) == 1
    assert v1_results[0].document_version_id == v1_version_id

    v2 = coordinator.deliver(command(f"{SHARED} governs retention. {V2_ONLY} applies.".encode()))
    v2_version_id = v2.document.document_version_id
    v2_publication = published(document_id)
    assert v2_publication[0] == v2_version_id
    assert v2_publication[1] is not None and v2_publication[2] is not None
    assert v2_publication[1] != v1_publication[1]
    assert v2_publication[2] != v1_publication[2]
    assert published_vectors() == (v2_publication[2],)

    shared_results = hybrid_search(SHARED)
    assert len(shared_results) == 1
    assert shared_results[0].document_version_id == v2_version_id
    assert all(
        result.document_version_id != v1_version_id
        for result in hybrid_search(V1_ONLY)
    )

    delivery_repository.rollback_publication(
        tenant_id=TENANT_ID,
        document_id=document_id,
        document_version_id=v1_version_id,
        lexical_generation_id=v1_publication[1],
        vector_generation_id=v1_publication[2],
    )
    assert published(document_id)[0] == v1_version_id
    assert published_vectors() == (v1_publication[2],)
    assert hybrid_search(SHARED)[0].document_version_id == v1_version_id
    assert asyncio.run(
        vector_search.search(
            tenant_id=OTHER_TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            query=V1_ONLY,
        )
    ) == ()
    print("Hybrid publication integration check passed.")


if __name__ == "__main__":
    main()
