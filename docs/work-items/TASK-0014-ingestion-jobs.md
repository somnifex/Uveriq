# TASK-0014: Retryable Canonicalization Jobs

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Run retained-source canonicalization through a durable, tenant-safe job state machine with bounded attempts and safe observability.

## Scope

- In: PostgreSQL job records, idempotent enqueue, exclusive lease-based claims, bounded retry/permanent failure states, canonical output linkage, safe error codes, disposable integration verification.
- Out: external queue brokers, HTTP APIs, chunking/indexing jobs, scheduling daemons, model calls, and raw error persistence.

## Dependencies

- `TASK-0011`, `TASK-0012`, and `TASK-0013` are complete.
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/INGESTION.md`
- `docs/adr/0004-authoritative-document-schema.md`

## Acceptance Criteria

- [x] one source and processor identity creates only one job under retry.
- [x] claims are exclusive and expired leases can be reclaimed within a fixed attempt budget.
- [x] transient failures become retryable; invalid/unsupported content becomes permanent.
- [x] successful jobs link to the idempotent canonical document and do not rerun.
- [x] tenant isolation is enforced before a job record is created.
- [x] observability exposes only stable status, counts, timestamps, and safe error codes.

## Tests

- unit state-machine tests with deterministic fakes.
- disposable PostgreSQL/S3 integration covering transient retry, permanent failure, success idempotency, and tenant isolation.

## Status

- Implemented: migration `0005_ingestion_jobs`, PostgreSQL-backed idempotent job identity, exclusive expiring claims, bounded attempt transitions, safe failure classification, and canonical output linkage.
- Tests: 43 Python tests passed; job integration passed transient retry, permanent failure, success idempotency, lease recovery, and tenant isolation; migration integration passed three empty/repeatable lifecycles; Node lint, typecheck, 14 tests, and production builds passed.
- Remaining issues: no always-on scheduler or HTTP job API; Phase 3 projection jobs will reuse this state-machine boundary after chunking exists.
