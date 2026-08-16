from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol
from uuid import UUID

from uveriq.ingestion.canonicalization import CanonicalizationError, CanonicalizationResult
from uveriq.ingestion.source_retention import IngestionIntegrityError


class JobStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    RETRYABLE = "retryable"
    FAILED = "failed"
    SUCCEEDED = "succeeded"


@dataclass(frozen=True, slots=True)
class IngestionJob:
    id: UUID
    source_file_id: UUID
    stage: str
    processor_name: str
    processor_version: str
    status: JobStatus
    attempt_count: int
    max_attempts: int
    next_attempt_at: datetime | None
    lease_expires_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
    last_error_code: str | None
    output_canonical_document_id: UUID | None
    created_at: datetime
    updated_at: datetime


class JobRepository(Protocol):
    def ensure(
        self,
        *,
        tenant_id: UUID,
        source_file_id: UUID,
        stage: str,
        processor_name: str,
        processor_version: str,
        max_attempts: int,
    ) -> IngestionJob: ...

    def claim(self, job_id: UUID, *, lease_seconds: int) -> IngestionJob | None: ...

    def get(self, job_id: UUID) -> IngestionJob: ...

    def succeed(self, job_id: UUID, output_id: UUID) -> IngestionJob: ...

    def fail(self, job_id: UUID, *, error_code: str, retryable: bool) -> IngestionJob: ...


class Canonicalizer(Protocol):
    def canonicalize(self, *, tenant_id: UUID, source_file_id: UUID) -> CanonicalizationResult: ...


class CanonicalizationJobRunner:
    stage = "canonicalize"
    processor_name = "pi-canonicalization-pipeline"
    processor_version = "1"

    def __init__(
        self,
        repository: JobRepository,
        canonicalizer: Canonicalizer,
        *,
        max_attempts: int = 3,
        lease_seconds: int = 300,
    ) -> None:
        if max_attempts < 1 or lease_seconds < 1:
            raise ValueError("Job attempt and lease budgets must be positive")
        self._repository = repository
        self._canonicalizer = canonicalizer
        self._max_attempts = max_attempts
        self._lease_seconds = lease_seconds

    def run(self, *, tenant_id: UUID, source_file_id: UUID) -> IngestionJob:
        job = self._repository.ensure(
            tenant_id=tenant_id,
            source_file_id=source_file_id,
            stage=self.stage,
            processor_name=self.processor_name,
            processor_version=self.processor_version,
            max_attempts=self._max_attempts,
        )
        if job.status in {JobStatus.SUCCEEDED, JobStatus.FAILED}:
            return job
        claimed = self._repository.claim(job.id, lease_seconds=self._lease_seconds)
        if claimed is None:
            return self._repository.get(job.id)
        try:
            result = self._canonicalizer.canonicalize(
                tenant_id=tenant_id,
                source_file_id=source_file_id,
            )
        except (CanonicalizationError, IngestionIntegrityError):
            return self._repository.fail(
                job.id,
                error_code="invalid_source",
                retryable=False,
            )
        except Exception:
            return self._repository.fail(
                job.id,
                error_code="temporary_failure",
                retryable=True,
            )
        return self._repository.succeed(job.id, result.canonical_document_id)
