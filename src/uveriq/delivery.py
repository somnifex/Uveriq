from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from uveriq.async_util import run_coroutine
from uveriq.chunking import ChunkingError, ProjectionResult
from uveriq.delivery_graph import DeliveryGraphIndexer
from uveriq.domain import ChunkingStrategy
from uveriq.ingestion import (
    CanonicalizationError,
    CanonicalizationResult,
    IngestionIntegrityError,
    IngestionJob,
    JobStatus,
    RetainSourceCommand,
    RetainedSource,
)
from uveriq.profiles import ProfileResult, ProfileRouter, ProfileSpec
from uveriq.retrieval import IndexGeneration
from uveriq.vector_retrieval import VectorPlan


@dataclass(frozen=True, slots=True)
class DeliveryDocument:
    document_id: UUID
    document_version_id: UUID
    source_file_id: UUID
    external_key: str
    title: str
    version_number: int
    filename: str
    media_type: str
    byte_size: int
    status: str
    job_id: UUID | None
    job_status: str | None
    projection_id: UUID | None
    created_at: datetime


@dataclass(frozen=True, slots=True)
class SourceDownload:
    source_file_id: UUID
    object_key: str
    filename: str
    media_type: str
    byte_size: int
    checksum_sha256: str


@dataclass(frozen=True, slots=True)
class DeliveryOutcome:
    document: DeliveryDocument
    created: bool


class SourceRetainer(Protocol):
    def retain(self, command: RetainSourceCommand) -> RetainedSource: ...


class Canonicalizer(Protocol):
    def canonicalize(self, *, tenant_id: UUID, source_file_id: UUID) -> CanonicalizationResult: ...


class Profiler(Protocol):
    def create(self, spec: ProfileSpec) -> ProfileResult: ...


class Projector(Protocol):
    def project(
        self,
        *,
        tenant_id: UUID,
        canonical_document_id: UUID,
        ingestion_profile_id: UUID,
    ) -> ProjectionResult: ...


class LexicalIndexer(Protocol):
    def index(
        self, *, tenant_id: UUID, projection_id: UUID, build_key: str
    ) -> IndexGeneration: ...


class VectorIndexer(Protocol):
    async def index(
        self, *, tenant_id: UUID, projection_id: UUID, build_key: str
    ) -> VectorPlan: ...


class DeliveryRepository(Protocol):
    def ensure_job(self, *, tenant_id: UUID, source_file_id: UUID) -> IngestionJob: ...
    def claim_job(self, job_id: UUID, *, lease_seconds: int) -> IngestionJob | None: ...
    def get_job(self, *, tenant_id: UUID, job_id: UUID) -> IngestionJob: ...
    def mark_processing(self, *, tenant_id: UUID, document_version_id: UUID) -> None: ...
    def complete(
        self,
        *,
        job_id: UUID,
        document_version_id: UUID,
        canonical_document_id: UUID,
        lexical_generation_id: UUID,
        vector_generation_id: UUID | None = None,
    ) -> IngestionJob: ...
    def fail(
        self,
        *,
        job_id: UUID,
        document_version_id: UUID,
        error_code: str,
        retryable: bool,
    ) -> IngestionJob: ...
    def document_for_version(
        self, *, tenant_id: UUID, document_version_id: UUID
    ) -> DeliveryDocument: ...
    def list_documents(
        self, *, tenant_id: UUID, knowledge_base_id: UUID
    ) -> tuple[DeliveryDocument, ...]: ...
    def source_for_download(self, *, tenant_id: UUID, source_file_id: UUID) -> SourceDownload: ...


class DeliveryCoordinator:
    stage = "deliver"
    processor_name = "pi-document-delivery"
    processor_version = "1"

    def __init__(
        self,
        *,
        sources: SourceRetainer,
        canonicalizer: Canonicalizer,
        profiler: Profiler,
        projector: Projector,
        indexer: LexicalIndexer,
        repository: DeliveryRepository,
        vector_indexer: VectorIndexer | None = None,
        profile_router: ProfileRouter | None = None,
        graph_indexer: DeliveryGraphIndexer | None = None,
        max_attempts: int = 3,
        lease_seconds: int = 900,
    ) -> None:
        if max_attempts < 1 or lease_seconds < 1:
            raise ValueError("Delivery attempt and lease budgets must be positive")
        self._sources = sources
        self._canonicalizer = canonicalizer
        self._profiler = profiler
        self._projector = projector
        self._indexer = indexer
        self._vector_indexer = vector_indexer
        self._profile_router = profile_router
        self._graph_indexer = graph_indexer
        self._repository = repository
        self._max_attempts = max_attempts
        self._lease_seconds = lease_seconds

    def deliver(self, command: RetainSourceCommand) -> DeliveryOutcome:
        retained = self._sources.retain(command)
        job = self._repository.ensure_job(
            tenant_id=command.tenant_id,
            source_file_id=retained.source_file_id,
        )
        if job.status not in {JobStatus.SUCCEEDED, JobStatus.FAILED}:
            claimed = self._repository.claim_job(job.id, lease_seconds=self._lease_seconds)
            if claimed is not None:
                job = self._execute(command, retained, claimed)
        document = self._repository.document_for_version(
            tenant_id=command.tenant_id,
            document_version_id=retained.document_version_id,
        )
        return DeliveryOutcome(document=document, created=retained.created)

    def _execute(
        self,
        command: RetainSourceCommand,
        retained: RetainedSource,
        job: IngestionJob,
    ) -> IngestionJob:
        self._repository.mark_processing(
            tenant_id=command.tenant_id,
            document_version_id=retained.document_version_id,
        )
        build_key = str(job.id)
        try:
            canonical = self._canonicalizer.canonicalize(
                tenant_id=command.tenant_id,
                source_file_id=retained.source_file_id,
            )
            profile = self._profile_router.select(
                tenant_id=command.tenant_id,
                knowledge_base_id=command.knowledge_base_id,
            ) if self._profile_router is not None else ProfileSpec(
                tenant_id=command.tenant_id,
                knowledge_base_id=command.knowledge_base_id,
                name="default-structure",
                strategy=ChunkingStrategy.STRUCTURE_AWARE,
                configuration={"max_tokens": 320},
            )
            profile = self._profiler.create(profile)
            projection = self._projector.project(
                tenant_id=command.tenant_id,
                canonical_document_id=canonical.canonical_document_id,
                ingestion_profile_id=profile.id,
            )
            generation = self._indexer.index(
                tenant_id=command.tenant_id,
                projection_id=projection.projection_id,
                build_key=build_key,
            )
            vector_generation_id = None
            if self._vector_indexer is not None:
                vector_generation = run_coroutine(
                    self._vector_indexer.index(
                        tenant_id=command.tenant_id,
                        projection_id=projection.projection_id,
                        build_key=build_key,
                    )
                )
                vector_generation_id = vector_generation.generation_id
        except (CanonicalizationError, IngestionIntegrityError, ChunkingError, ValueError):
            return self._repository.fail(
                job_id=job.id,
                document_version_id=retained.document_version_id,
                error_code="invalid_source",
                retryable=False,
            )
        except Exception:
            return self._repository.fail(
                job_id=job.id,
                document_version_id=retained.document_version_id,
                error_code="temporary_failure",
                retryable=True,
            )
        completed = self._repository.complete(
            job_id=job.id,
            document_version_id=retained.document_version_id,
            canonical_document_id=canonical.canonical_document_id,
            lexical_generation_id=generation.id,
            vector_generation_id=vector_generation_id,
        )
        if self._graph_indexer is not None:
            # Graph is a rebuildable derived index; extraction runs after the
            # lexical/vector publication so evidence materialization resolves
            # against the published document version. Failures are non-fatal.
            try:
                self._graph_indexer.index(
                    tenant_id=command.tenant_id,
                    knowledge_base_id=command.knowledge_base_id,
                    canonical_document_id=canonical.canonical_document_id,
                )
            except Exception:
                pass
        return completed

    def list_documents(
        self, *, tenant_id: UUID, knowledge_base_id: UUID
    ) -> tuple[DeliveryDocument, ...]:
        return self._repository.list_documents(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
        )

    def get_job(self, *, tenant_id: UUID, job_id: UUID) -> IngestionJob:
        return self._repository.get_job(tenant_id=tenant_id, job_id=job_id)

    def source_for_download(self, *, tenant_id: UUID, source_file_id: UUID) -> SourceDownload:
        return self._repository.source_for_download(
            tenant_id=tenant_id,
            source_file_id=source_file_id,
        )
