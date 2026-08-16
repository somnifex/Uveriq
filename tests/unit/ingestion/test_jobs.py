from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pi_rag.ingestion import (
    CanonicalizationJobRunner,
    CanonicalizationResult,
    IngestionJob,
    InvalidSourceContentError,
    JobStatus,
    KnowledgeBaseAccessError,
)

TENANT_ID = UUID("10000000-0000-0000-0000-000000000401")
SOURCE_ID = UUID("00000000-0000-0000-0000-000000000401")
CANONICAL_ID = UUID("00000000-0000-0000-0000-000000000402")


class FakeJobRepository:
    def __init__(self) -> None:
        self.job: IngestionJob | None = None

    def ensure(self, *, tenant_id: UUID, source_file_id: UUID, **values: object) -> IngestionJob:
        if tenant_id != TENANT_ID:
            raise KnowledgeBaseAccessError("Source file is unavailable.")
        if self.job is None:
            now = datetime.now(UTC)
            self.job = IngestionJob(
                id=uuid4(),
                source_file_id=source_file_id,
                stage=str(values["stage"]),
                processor_name=str(values["processor_name"]),
                processor_version=str(values["processor_version"]),
                status=JobStatus.QUEUED,
                attempt_count=0,
                max_attempts=int(values["max_attempts"]),
                next_attempt_at=None,
                lease_expires_at=None,
                started_at=None,
                finished_at=None,
                last_error_code=None,
                output_canonical_document_id=None,
                created_at=now,
                updated_at=now,
            )
        return self.job

    def claim(self, job_id: UUID, *, lease_seconds: int) -> IngestionJob | None:
        assert self.job is not None and self.job.id == job_id and lease_seconds > 0
        if self.job.status not in {JobStatus.QUEUED, JobStatus.RETRYABLE}:
            return None
        self.job = replace(
            self.job,
            status=JobStatus.RUNNING,
            attempt_count=self.job.attempt_count + 1,
        )
        return self.job

    def get(self, job_id: UUID) -> IngestionJob:
        assert self.job is not None and self.job.id == job_id
        return self.job

    def succeed(self, job_id: UUID, output_id: UUID) -> IngestionJob:
        assert self.job is not None and self.job.id == job_id
        self.job = replace(
            self.job,
            status=JobStatus.SUCCEEDED,
            output_canonical_document_id=output_id,
        )
        return self.job

    def fail(self, job_id: UUID, *, error_code: str, retryable: bool) -> IngestionJob:
        assert self.job is not None and self.job.id == job_id
        can_retry = retryable and self.job.attempt_count < self.job.max_attempts
        self.job = replace(
            self.job,
            status=JobStatus.RETRYABLE if can_retry else JobStatus.FAILED,
            last_error_code=error_code,
        )
        return self.job


class FakeCanonicalizer:
    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = outcomes
        self.calls = 0

    def canonicalize(self, *, tenant_id: UUID, source_file_id: UUID) -> CanonicalizationResult:
        assert tenant_id == TENANT_ID and source_file_id == SOURCE_ID
        outcome = self.outcomes[self.calls]
        self.calls += 1
        if isinstance(outcome, Exception):
            raise outcome
        assert isinstance(outcome, CanonicalizationResult)
        return outcome


def test_transient_failure_retries_same_job_then_stays_succeeded() -> None:
    repository = FakeJobRepository()
    canonicalizer = FakeCanonicalizer(
        [TimeoutError("provider detail"), CanonicalizationResult(CANONICAL_ID, 1, True)]
    )
    runner = CanonicalizationJobRunner(repository, canonicalizer)

    first = runner.run(tenant_id=TENANT_ID, source_file_id=SOURCE_ID)
    second = runner.run(tenant_id=TENANT_ID, source_file_id=SOURCE_ID)
    third = runner.run(tenant_id=TENANT_ID, source_file_id=SOURCE_ID)

    assert first.status == JobStatus.RETRYABLE
    assert first.last_error_code == "temporary_failure"
    assert second.status == JobStatus.SUCCEEDED
    assert second.output_canonical_document_id == CANONICAL_ID
    assert third.id == first.id
    assert third.attempt_count == 2
    assert canonicalizer.calls == 2


def test_invalid_source_is_permanent_and_does_not_retry() -> None:
    repository = FakeJobRepository()
    canonicalizer = FakeCanonicalizer([InvalidSourceContentError("unsafe detail")])
    runner = CanonicalizationJobRunner(repository, canonicalizer)

    first = runner.run(tenant_id=TENANT_ID, source_file_id=SOURCE_ID)
    second = runner.run(tenant_id=TENANT_ID, source_file_id=SOURCE_ID)

    assert first.status == JobStatus.FAILED
    assert first.last_error_code == "invalid_source"
    assert second.attempt_count == 1
    assert canonicalizer.calls == 1


def test_attempt_budget_converts_transient_failure_to_final_failure() -> None:
    repository = FakeJobRepository()
    canonicalizer = FakeCanonicalizer([TimeoutError("first"), TimeoutError("second")])
    runner = CanonicalizationJobRunner(repository, canonicalizer, max_attempts=2)

    runner.run(tenant_id=TENANT_ID, source_file_id=SOURCE_ID)
    final = runner.run(tenant_id=TENANT_ID, source_file_id=SOURCE_ID)

    assert final.status == JobStatus.FAILED
    assert final.attempt_count == 2
    assert final.last_error_code == "temporary_failure"


def test_tenant_is_checked_before_job_creation() -> None:
    repository = FakeJobRepository()
    runner = CanonicalizationJobRunner(repository, FakeCanonicalizer([]))

    try:
        runner.run(tenant_id=uuid4(), source_file_id=SOURCE_ID)
    except KnowledgeBaseAccessError:
        pass
    else:
        raise AssertionError("Cross-tenant job was accepted")

    assert repository.job is None
