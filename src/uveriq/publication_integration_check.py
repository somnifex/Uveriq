from __future__ import annotations

from uuid import UUID

import psycopg

from uveriq.chunking import ProjectionService, StructureAwareChunker
from uveriq.chunking_postgres import PostgresProjectionRepository
from uveriq.delivery import DeliveryCoordinator
from uveriq.delivery_api import BM25ReadinessService
from uveriq.delivery_postgres import PostgresDeliveryRepository
from uveriq.evidence import EvidenceResponseAssembler
from uveriq.evidence_postgres import PostgresEvidenceRepository
from uveriq.ingestion import (
    CanonicalizationService,
    KnowledgeBaseAccessError,
    ParserRegistry,
    PlainTextParser,
    RetainSourceCommand,
    SourceRetentionService,
)
from uveriq.ingestion.canonical_postgres import PostgresCanonicalRepository
from uveriq.ingestion.integration_check import create_bucket, require_environment
from uveriq.ingestion.postgres import PostgresSourceIngestionRepository
from uveriq.opensearch_bm25 import OpenSearchBM25Backend
from uveriq.profiles import ProfileService, ProfileSpec
from uveriq.profiles_postgres import PostgresProfileRepository
from uveriq.retrieval import BM25SearchService, LexicalIndexService
from uveriq.retrieval_postgres import (
    PostgresIndexGenerationRepository,
    PostgresPublicationRepository,
)
from uveriq.storage import S3ObjectStore
from uveriq.domain import ChunkingStrategy

TENANT_ID = UUID("10000000-0000-0000-0000-000000001901")
OTHER_TENANT_ID = UUID("10000000-0000-0000-0000-000000001999")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000001901")

V1_ONLY = "legacyquasar"
V2_ONLY = "freshnebula"
SHARED = "sharedsignal"


def command(content: bytes) -> RetainSourceCommand:
    return RetainSourceCommand(
        TENANT_ID,
        KNOWLEDGE_BASE_ID,
        "publication-policy",
        "Publication Policy",
        "publication.txt",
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
            "insert into knowledge_bases (id, tenant_id, slug, name) values (%s, %s, 'publication', 'Publication')",
            (KNOWLEDGE_BASE_ID, TENANT_ID),
        )

    store = S3ObjectStore(
        endpoint_url=endpoint,
        access_key=access_key,
        secret_key=secret_key,
        bucket=bucket,
    )
    sources = SourceRetentionService(store, PostgresSourceIngestionRepository(database_url))
    canonicalizer = CanonicalizationService(
        store,
        PostgresCanonicalRepository(database_url),
        ParserRegistry((PlainTextParser(),)),
    )
    profiles = ProfileService(PostgresProfileRepository(database_url))
    projector = ProjectionService(
        PostgresProjectionRepository(database_url),
        StructureAwareChunker(),
    )
    generation_repository = PostgresIndexGenerationRepository(database_url)
    backend = OpenSearchBM25Backend(opensearch_url)
    indexer = LexicalIndexService(generation_repository, backend)
    delivery_repository = PostgresDeliveryRepository(database_url)
    coordinator = DeliveryCoordinator(
        sources=sources,
        canonicalizer=canonicalizer,
        profiler=profiles,
        projector=projector,
        indexer=indexer,
        repository=delivery_repository,
    )
    publications = PostgresPublicationRepository(database_url)
    finder = BM25SearchService(publications, backend)
    assembler = EvidenceResponseAssembler(PostgresEvidenceRepository(database_url))
    readiness = BM25ReadinessService(
        coordinator,
        publications,
        backend,
        index_name=PostgresIndexGenerationRepository.index_name,
    )

    assert readiness.read(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
    ) == {
        "retrieval": {"bm25": False},
        "unavailable_reasons": {"retrieval": {"bm25": "index_not_ready"}},
    }

    v1 = coordinator.deliver(command(f"{SHARED} governs retention. {V1_ONLY} applies.".encode()))
    assert v1.document.status == "ready"
    assert v1.document.version_number == 1
    document_id = v1.document.document_id
    v1_version_id = v1.document.document_version_id
    with psycopg.connect(database_url) as connection:
        v1_generation_id = connection.execute(
            "select lexical_generation_id from document_publications where document_id = %s",
            (document_id,),
        ).fetchone()[0]
    assert readiness.read(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
    ) == {
        "retrieval": {"bm25": True},
        "unavailable_reasons": {"retrieval": {}},
    }

    v1_results = finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query=V1_ONLY,
    )
    assert len(v1_results) == 1
    assert v1_results[0].document_version_id == v1_version_id

    retained_v2 = sources.retain(
        command(f"{SHARED} governs retention. {V2_ONLY} applies.".encode())
    )
    assert retained_v2.document_id == document_id
    assert retained_v2.version_number == 2
    v2_version_id = retained_v2.document_version_id
    canonical_v2 = canonicalizer.canonicalize(
        tenant_id=TENANT_ID,
        source_file_id=retained_v2.source_file_id,
    )
    profile = profiles.create(
        ProfileSpec(
            TENANT_ID,
            KNOWLEDGE_BASE_ID,
            "default-structure",
            ChunkingStrategy.STRUCTURE_AWARE,
            {"max_tokens": 320},
        )
    )
    projection_v2 = projector.project(
        tenant_id=TENANT_ID,
        canonical_document_id=canonical_v2.canonical_document_id,
        ingestion_profile_id=profile.id,
    )

    failed_generation = generation_repository.prepare(
        tenant_id=TENANT_ID,
        projection_id=projection_v2.projection_id,
        build_key="publication-v2-failed-build",
    )
    assert failed_generation.status == "building"
    backend.ensure_index(failed_generation.index_name)
    backend.upsert(failed_generation.index_name, failed_generation.documents)

    assert finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query=V2_ONLY,
    ) == ()
    assert readiness.read(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
    )["retrieval"] == {"bm25": True}
    assert finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query=V1_ONLY,
    )[0].document_version_id == v1_version_id

    generation_repository.fail(failed_generation.id, "injected_failure")
    try:
        delivery_repository.publish_ready_generation(
            tenant_id=TENANT_ID,
            document_id=document_id,
            document_version_id=v2_version_id,
            lexical_generation_id=failed_generation.id,
        )
    except KnowledgeBaseAccessError:
        pass
    else:
        raise AssertionError("A failed generation was published")
    assert finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query=V1_ONLY,
    )[0].document_version_id == v1_version_id
    assert finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query=V2_ONLY,
    ) == ()

    try:
        readiness.read(
            tenant_id=OTHER_TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
        )
    except KnowledgeBaseAccessError:
        pass
    else:
        raise AssertionError("Cross-tenant capability readiness was accepted")

    v2_generation = indexer.index(
        tenant_id=TENANT_ID,
        projection_id=projection_v2.projection_id,
        build_key="publication-v2-successful-build",
    )
    assert v2_generation.id not in {v1_generation_id, failed_generation.id}
    with psycopg.connect(database_url) as connection:
        connection.execute(
            "update document_versions set status = 'ready' where id = %s",
            (v2_version_id,),
        )
    delivery_repository.publish_ready_generation(
        tenant_id=TENANT_ID,
        document_id=document_id,
        document_version_id=v2_version_id,
        lexical_generation_id=v2_generation.id,
    )

    assert finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query=V1_ONLY,
    ) == ()
    v2_results = finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query=V2_ONLY,
    )
    assert len(v2_results) == 1
    assert v2_results[0].document_version_id == v2_version_id

    shared_candidates = finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query=SHARED,
    )
    assert len(shared_candidates) == 1
    response = assembler.assemble(
        query=SHARED,
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        candidates=shared_candidates,
        request_id="publication-integration",
    )
    assert len(response.results) == 1
    assert response.results[0].document_version_id == v2_version_id
    assert response.citations
    assert {source.document_version_id for source in response.source_files} == {v2_version_id}
    evidence_ids = tuple(
        evidence_id
        for citation in response.citations
        for evidence_id in citation.evidence_ids
    )
    with psycopg.connect(database_url) as connection:
        evidence_versions = connection.execute(
            """
            select distinct c.document_version_id
            from evidence e
            join canonical_documents c on c.id = e.canonical_document_id
            where e.id = any(%s)
            """,
            (list(evidence_ids),),
        ).fetchall()
    assert evidence_versions == [(v2_version_id,)]

    delivery_repository.rollback_publication(
        tenant_id=TENANT_ID,
        document_id=document_id,
        document_version_id=v1_version_id,
        lexical_generation_id=v1_generation_id,
    )
    assert finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query=V2_ONLY,
    ) == ()
    assert finder.search(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query=V1_ONLY,
    )[0].document_version_id == v1_version_id
    assert finder.search(
        tenant_id=OTHER_TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        query=V1_ONLY,
    ) == ()

    with psycopg.connect(database_url) as connection:
        publication = connection.execute(
            """
            select document_version_id, lexical_generation_id, revision
            from document_publications where document_id = %s
            """,
            (document_id,),
        ).fetchone()
        history = connection.execute(
            """
            select revision, action, document_version_id, lexical_generation_id
            from document_publication_history
            where document_id = %s order by revision
            """,
            (document_id,),
        ).fetchall()
        failed_status = connection.execute(
            "select status, last_error_code from index_generations where id = %s",
            (failed_generation.id,),
        ).fetchone()
    assert publication == (v1_version_id, v1_generation_id, 3)
    assert history == [
        (1, "publish", v1_version_id, v1_generation_id),
        (2, "publish", v2_version_id, v2_generation.id),
        (3, "rollback", v1_version_id, v1_generation_id),
    ]
    assert failed_status == ("failed", "injected_failure")
    print("Document publication integration check passed.")


if __name__ == "__main__":
    main()
