from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import UUID

from uveriq.delivery import DeliveryCoordinator, DeliveryDocument, SourceDownload
from uveriq.domain import ChunkingStrategy
from uveriq.ingestion import (
    CanonicalizationResult,
    IngestionJob,
    InvalidSourceContentError,
    JobStatus,
    RetainSourceCommand,
    RetainedSource,
)
from uveriq.chunking import ProjectionResult
from uveriq.profiles import ProfileResult, ProfileSpec


TENANT = UUID("10000000-0000-4000-8000-000000000001")
KB = UUID("20000000-0000-4000-8000-000000000001")
DOCUMENT = UUID("30000000-0000-4000-8000-000000000001")
VERSION = UUID("40000000-0000-4000-8000-000000000001")
SOURCE = UUID("50000000-0000-4000-8000-000000000001")
JOB = UUID("60000000-0000-4000-8000-000000000001")
CANONICAL = UUID("70000000-0000-4000-8000-000000000001")
PROFILE = UUID("80000000-0000-4000-8000-000000000001")
PROJECTION = UUID("90000000-0000-4000-8000-000000000001")
GENERATION = UUID("a0000000-0000-4000-8000-000000000001")
NOW = datetime(2026, 8, 15, tzinfo=UTC)


def ingestion_job(status: JobStatus) -> IngestionJob:
    return IngestionJob(
        JOB,
        SOURCE,
        "deliver",
        "pi-document-delivery",
        "1",
        status,
        1 if status != JobStatus.QUEUED else 0,
        3,
        None,
        NOW if status == JobStatus.RUNNING else None,
        NOW if status != JobStatus.QUEUED else None,
        NOW if status in {JobStatus.SUCCEEDED, JobStatus.FAILED} else None,
        None,
        CANONICAL if status == JobStatus.SUCCEEDED else None,
        NOW,
        NOW,
    )


class FakeRepository:
    def __init__(self) -> None:
        self.status = "pending"
        self.job = ingestion_job(JobStatus.QUEUED)
        self.projection_id = None
        self.failure: tuple[str, bool] | None = None
        self.completed_vector_generation_id = None

    def ensure_job(self, **_kwargs):
        return self.job

    def claim_job(self, _job_id, *, lease_seconds):
        assert lease_seconds == 900
        self.job = ingestion_job(JobStatus.RUNNING)
        return self.job

    def get_job(self, **_kwargs):
        return self.job

    def mark_processing(self, **_kwargs):
        self.status = "processing"

    def complete(self, **kwargs):
        assert kwargs["canonical_document_id"] == CANONICAL
        assert kwargs["lexical_generation_id"] == GENERATION
        self.completed_vector_generation_id = kwargs.get("vector_generation_id")
        self.status = "ready"
        self.projection_id = PROJECTION
        self.job = ingestion_job(JobStatus.SUCCEEDED)
        return self.job

    def fail(self, **kwargs):
        self.failure = (kwargs["error_code"], kwargs["retryable"])
        self.status = "failed" if not kwargs["retryable"] else "processing"
        self.job = ingestion_job(
            JobStatus.RETRYABLE if kwargs["retryable"] else JobStatus.FAILED
        )
        return self.job

    def document_for_version(self, **_kwargs):
        return DeliveryDocument(
            DOCUMENT,
            VERSION,
            SOURCE,
            "policy",
            "Policy",
            1,
            "policy.md",
            "text/markdown",
            25,
            self.status,
            JOB,
            self.job.status.value,
            self.projection_id,
            NOW,
        )

    def list_documents(self, **_kwargs):
        return (self.document_for_version(),)

    def source_for_download(self, **_kwargs):
        return SourceDownload(SOURCE, "key", "policy.md", "text/markdown", 25, "a" * 64)


class FakeSources:
    def retain(self, command):
        assert command.tenant_id == TENANT
        return RetainedSource(DOCUMENT, VERSION, SOURCE, 1, "key", "a" * 64, True)


def command() -> RetainSourceCommand:
    return RetainSourceCommand(
        TENANT,
        KB,
        "policy",
        "Policy",
        "policy.md",
        "text/markdown",
        b"# Policy\n\nRetain canonical evidence.",
    )


def coordinator(repository, canonicalizer, vector_indexer=None):
    return DeliveryCoordinator(
        sources=FakeSources(),
        canonicalizer=canonicalizer,
        profiler=SimpleNamespace(
            create=lambda spec: ProfileResult(PROFILE, 1, "b" * 64, NOW, True)
        ),
        projector=SimpleNamespace(
            project=lambda **_kwargs: ProjectionResult(PROJECTION, 1, True)
        ),
        indexer=SimpleNamespace(index=lambda **_kwargs: SimpleNamespace(id=GENERATION)),
        vector_indexer=vector_indexer,
        repository=repository,
    )


def test_delivery_completes_only_after_canonical_projection_and_index() -> None:
    repository = FakeRepository()
    service = coordinator(
        repository,
        SimpleNamespace(
            canonicalize=lambda **_kwargs: CanonicalizationResult(CANONICAL, 2, True)
        ),
    )

    outcome = service.deliver(command())

    assert outcome.created is True
    assert outcome.document.status == "ready"
    assert outcome.document.job_status == "succeeded"
    assert outcome.document.projection_id == PROJECTION
    assert repository.failure is None


def test_invalid_source_fails_permanently_without_indexing() -> None:
    repository = FakeRepository()

    def invalid(**_kwargs):
        raise InvalidSourceContentError("invalid")

    service = coordinator(repository, SimpleNamespace(canonicalize=invalid))

    outcome = service.deliver(command())

    assert outcome.document.status == "failed"
    assert outcome.document.job_status == "failed"
    assert repository.failure == ("invalid_source", False)


class FakeVectorIndexer:
    def __init__(self) -> None:
        self.build_keys: list[tuple[UUID, UUID, str]] = []

    async def index(self, *, tenant_id: UUID, projection_id: UUID, build_key: str):
        self.build_keys.append((tenant_id, projection_id, build_key))
        return SimpleNamespace(generation_id=GENERATION)


def test_delivery_builds_lexical_and_vector_under_one_stable_build_key() -> None:
    repository = FakeRepository()
    vector_indexer = FakeVectorIndexer()
    service = coordinator(
        repository,
        SimpleNamespace(
            canonicalize=lambda **_kwargs: CanonicalizationResult(CANONICAL, 2, True)
        ),
        vector_indexer=vector_indexer,
    )

    outcome = service.deliver(command())

    assert outcome.document.status == "ready"
    assert vector_indexer.build_keys == [(TENANT, PROJECTION, str(JOB))]
    assert repository.completed_vector_generation_id == GENERATION


def test_delivery_uses_profile_router_when_configured() -> None:
    repository = FakeRepository()
    routed = ProfileSpec(
        TENANT,
        KB,
        "routed-profile",
        ChunkingStrategy.FIXED_TOKEN,
        {"max_tokens": 100},
    )
    seen: dict[str, ProfileSpec] = {}

    def create(spec: ProfileSpec):
        seen["spec"] = spec
        return ProfileResult(PROFILE, 1, "b" * 64, NOW, True)

    service = DeliveryCoordinator(
        sources=FakeSources(),
        canonicalizer=SimpleNamespace(
            canonicalize=lambda **_kwargs: CanonicalizationResult(CANONICAL, 2, True)
        ),
        profiler=SimpleNamespace(create=create),
        projector=SimpleNamespace(
            project=lambda **_kwargs: ProjectionResult(PROJECTION, 1, True)
        ),
        indexer=SimpleNamespace(index=lambda **_kwargs: SimpleNamespace(id=GENERATION)),
        repository=repository,
        profile_router=SimpleNamespace(
            select=lambda **_kwargs: routed,
        ),
    )

    service.deliver(command())

    assert seen["spec"] == routed


class RecordingGraphIndexer:
    def __init__(self, *, result) -> None:
        self._result = result
        self.calls: list[dict[str, object]] = []

    def index(self, *, tenant_id, knowledge_base_id, canonical_document_id):
        self.calls.append(
            {
                "tenant_id": tenant_id,
                "knowledge_base_id": knowledge_base_id,
                "canonical_document_id": canonical_document_id,
            }
        )
        return self._result


def test_delivery_invokes_graph_indexer_after_projection_when_configured() -> None:
    repository = FakeRepository()
    from uveriq.delivery_graph import GraphIndexResult

    graph_indexer = RecordingGraphIndexer(result=GraphIndexResult(None, "no_evidence"))
    service = DeliveryCoordinator(
        sources=FakeSources(),
        canonicalizer=SimpleNamespace(
            canonicalize=lambda **_kwargs: CanonicalizationResult(CANONICAL, 2, True)
        ),
        profiler=SimpleNamespace(
            create=lambda spec: ProfileResult(PROFILE, 1, "b" * 64, NOW, True)
        ),
        projector=SimpleNamespace(
            project=lambda **_kwargs: ProjectionResult(PROJECTION, 1, True)
        ),
        indexer=SimpleNamespace(index=lambda **_kwargs: SimpleNamespace(id=GENERATION)),
        repository=repository,
        graph_indexer=graph_indexer,
    )

    outcome = service.deliver(command())

    assert outcome.document.status == "ready"
    assert len(graph_indexer.calls) == 1
    call = graph_indexer.calls[0]
    assert call["tenant_id"] == TENANT
    assert call["knowledge_base_id"] == KB
    assert call["canonical_document_id"] == CANONICAL


def test_delivery_graph_extraction_failure_does_not_block_publication() -> None:
    repository = FakeRepository()
    from uveriq.delivery_graph import GraphIndexResult

    graph_indexer = RecordingGraphIndexer(result=GraphIndexResult(None, "extraction_failed"))
    service = DeliveryCoordinator(
        sources=FakeSources(),
        canonicalizer=SimpleNamespace(
            canonicalize=lambda **_kwargs: CanonicalizationResult(CANONICAL, 2, True)
        ),
        profiler=SimpleNamespace(
            create=lambda spec: ProfileResult(PROFILE, 1, "b" * 64, NOW, True)
        ),
        projector=SimpleNamespace(
            project=lambda **_kwargs: ProjectionResult(PROJECTION, 1, True)
        ),
        indexer=SimpleNamespace(index=lambda **_kwargs: SimpleNamespace(id=GENERATION)),
        repository=repository,
        graph_indexer=graph_indexer,
    )

    outcome = service.deliver(command())

    assert outcome.document.status == "ready"
    assert outcome.document.job_status == "succeeded"
    assert len(graph_indexer.calls) == 1


def test_delivery_without_graph_indexer_is_unchanged() -> None:
    repository = FakeRepository()
    service = DeliveryCoordinator(
        sources=FakeSources(),
        canonicalizer=SimpleNamespace(
            canonicalize=lambda **_kwargs: CanonicalizationResult(CANONICAL, 2, True)
        ),
        profiler=SimpleNamespace(
            create=lambda spec: ProfileResult(PROFILE, 1, "b" * 64, NOW, True)
        ),
        projector=SimpleNamespace(
            project=lambda **_kwargs: ProjectionResult(PROJECTION, 1, True)
        ),
        indexer=SimpleNamespace(index=lambda **_kwargs: SimpleNamespace(id=GENERATION)),
        repository=repository,
    )

    outcome = service.deliver(command())

    assert outcome.document.status == "ready"
    assert repository.failure is None
