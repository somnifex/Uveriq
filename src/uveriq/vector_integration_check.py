from __future__ import annotations

import asyncio
from uuid import UUID

import psycopg

from uveriq.chunking import ParentChildChunker, ProjectionService
from uveriq.chunking_postgres import PostgresProjectionRepository
from uveriq.domain import ChunkingStrategy
from uveriq.ingestion import (
    CanonicalizationService,
    ParserRegistry,
    PlainTextParser,
    RetainSourceCommand,
    SourceRetentionService,
)
from uveriq.ingestion.canonical_postgres import PostgresCanonicalRepository
from uveriq.ingestion.integration_check import create_bucket, require_environment
from uveriq.ingestion.postgres import PostgresSourceIngestionRepository
from uveriq.opensearch_bm25 import OpenSearchBM25Backend, OpenSearchVectorBackend
from uveriq.profiles import ProfileService, ProfileSpec
from uveriq.profiles_postgres import PostgresProfileRepository
from uveriq.providers import EmbeddingRequest, EmbeddingResult, RerankRequest, RerankResult
from uveriq.retrieval import BM25SearchService, LexicalIndexService
from uveriq.retrieval_postgres import PostgresIndexGenerationRepository
from uveriq.retrieval_postgres import PostgresPublicationRepository
from uveriq.delivery_postgres import PostgresDeliveryRepository
from uveriq.storage import S3ObjectStore
from uveriq.vector_postgres import PostgresVectorRepository
from uveriq.vector_retrieval import (
    EmbeddingIdentity,
    HybridSearchService,
    VectorIndexService,
    VectorSearchService,
)

TENANT_ID = UUID("10000000-0000-0000-0000-000000001201")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000001201")
IDENTITY = EmbeddingIdentity("fixture", "fixture-embedding", "1", 4)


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


class DeterministicReranker:
    async def rerank(self, request: RerankRequest):
        return tuple(
            RerankResult(candidate.id, float(len(candidate.text)))
            for candidate in request.candidates[: request.limit]
        )


async def run() -> None:
    database_url = require_environment("DATABASE_URL")
    opensearch_url = require_environment("OPENSEARCH_URL")
    endpoint = require_environment("OBJECT_STORAGE_ENDPOINT")
    access_key = require_environment("OBJECT_STORAGE_ACCESS_KEY")
    secret_key = require_environment("OBJECT_STORAGE_SECRET_KEY")
    bucket = require_environment("OBJECT_STORAGE_BUCKET")
    create_bucket(endpoint, access_key, secret_key, bucket)
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "insert into knowledge_bases (id, tenant_id, slug, name) values (%s, %s, 'hybrid', 'Hybrid')",
            (KNOWLEDGE_BASE_ID, TENANT_ID),
        )
    store = S3ObjectStore(
        endpoint_url=endpoint,
        access_key=access_key,
        secret_key=secret_key,
        bucket=bucket,
    )
    retained = SourceRetentionService(store, PostgresSourceIngestionRepository(database_url)).retain(
        RetainSourceCommand(
            TENANT_ID,
            KNOWLEDGE_BASE_ID,
            "hybrid-policy",
            "Hybrid Policy",
            "hybrid.txt",
            "text/plain",
            b"retain canonical evidence for every citation\n\nsearch indexes are rebuildable projections",
        )
    )
    canonical = CanonicalizationService(
        store,
        PostgresCanonicalRepository(database_url),
        ParserRegistry((PlainTextParser(),)),
    ).canonicalize(tenant_id=TENANT_ID, source_file_id=retained.source_file_id)
    profile = ProfileService(PostgresProfileRepository(database_url)).create(
        ProfileSpec(
            TENANT_ID,
            KNOWLEDGE_BASE_ID,
            "hybrid",
            ChunkingStrategy.PARENT_CHILD,
            {"parent_max_tokens": 8, "child_max_tokens": 4, "child_overlap_tokens": 1},
        )
    )
    projection = ProjectionService(
        PostgresProjectionRepository(database_url), ParentChildChunker()
    ).project(
        tenant_id=TENANT_ID,
        canonical_document_id=canonical.canonical_document_id,
        ingestion_profile_id=profile.id,
    )

    lexical_backend = OpenSearchBM25Backend(opensearch_url)
    delivery_repository = PostgresDeliveryRepository(database_url)
    lexical_generation = LexicalIndexService(
        PostgresIndexGenerationRepository(database_url), lexical_backend
    ).index(
        tenant_id=TENANT_ID,
        projection_id=projection.projection_id,
        build_key="vector-integration-lexical-build",
    )
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "update document_versions set status = 'ready' where id = %s",
            (retained.document_version_id,),
        )
    delivery_repository.publish_ready_generation(
        tenant_id=TENANT_ID,
        document_id=retained.document_id,
        document_version_id=retained.document_version_id,
        lexical_generation_id=lexical_generation.id,
    )
    provider = DeterministicEmbeddingProvider()
    vector_backend = OpenSearchVectorBackend(opensearch_url)
    publications = PostgresPublicationRepository(database_url)
    vector_indexer = VectorIndexService(
        PostgresVectorRepository(database_url), vector_backend, provider, IDENTITY
    )
    build_key = "vector-integration-lexical-build"
    first = await vector_indexer.index(
        tenant_id=TENANT_ID,
        projection_id=projection.projection_id,
        build_key=build_key,
    )
    retry = await vector_indexer.index(
        tenant_id=TENANT_ID,
        projection_id=projection.projection_id,
        build_key=build_key,
    )
    assert first.generation_id == retry.generation_id
    assert provider.calls == 1

    delivery_repository.publish_ready_generation(
        tenant_id=TENANT_ID,
        document_id=retained.document_id,
        document_version_id=retained.document_version_id,
        lexical_generation_id=lexical_generation.id,
        vector_generation_id=first.generation_id,
    )

    vector_search = VectorSearchService(publications, vector_backend, provider, IDENTITY)
    hybrid = HybridSearchService(
        BM25SearchService(publications, lexical_backend),
        vector_search,
        DeterministicReranker(),
        rerank_budget=5,
    )
    results = await hybrid.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="canonical evidence",
        limit=3,
    )
    assert len(results) == 1
    assert results[0].document_id == retained.document_id
    assert await vector_search.search(
        tenant_id=UUID("10000000-0000-0000-0000-000000001999"),
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query="canonical evidence",
    ) == ()
    assert provider.calls == 2

    with psycopg.connect(database_url) as connection:
        counts = connection.execute(
            """
            select
              (select count(*) from embedding_records),
              (select count(*) from index_generations),
              (select count(*) from index_generations where status = 'ready')
            """
        ).fetchone()
        publication = connection.execute(
            "select vector_generation_id from document_publications where document_id = %s",
            (retained.document_id,),
        ).fetchone()
    assert counts == (4, 2, 2)
    assert publication == (first.generation_id,)
    print("Vector and hybrid retrieval integration check passed.")


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
