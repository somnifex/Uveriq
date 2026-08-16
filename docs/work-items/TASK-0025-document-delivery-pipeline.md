# TASK-0025: Document Delivery Pipeline

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Deliver an authenticated, observable path from source upload to a ready BM25 projection without duplicating the Python ingestion runtime.

## Scope

- In: internal Python delivery service, authenticated document upload/list/status/source operations, source retention, canonicalization, structure-aware projection, BM25 indexing, durable retryable job state, disposable end-to-end tests.
- Out: vector/live-model indexing, search response assembly, Pi query execution, browser UI, production deployment topology.

## Dependencies

- `TASK-0024`
- `docs/architecture/SYSTEM.md`
- `docs/adr/0002-ephemeral-development-infrastructure.md`
- `docs/adr/0004-authoritative-document-schema.md`
- `docs/adr/0005-projection-evidence-provenance.md`
- `docs/adr/0008-internal-python-runtime-api.md`

## Acceptance Criteria

- [x] an authenticated upload retains the original source and produces one retry-idempotent document version.
- [x] delivery parses canonical knowledge, creates a structure-aware projection, and indexes ready chunks in BM25.
- [x] durable job state reports queued/running/succeeded/failed without exposing private document contents or credentials.
- [x] document listing is tenant and knowledge-base scoped and exposes delivery status.
- [x] authorized source download returns the immutable original bytes; cross-tenant and invalid-key access fail safely.
- [x] default tests use local deterministic parsers and no real model calls.

## Tests

- Python and Node unit tests plus a disposable PostgreSQL/OpenSearch/object-storage end-to-end integration.
- Live-model tests are excluded because this pipeline does not require a model provider.

## Implementation Plan

1. Add the retryable delivery orchestrator and narrow internal Python API.
2. Add authenticated control-plane document routes and stable contracts.
3. Verify upload through canonicalization, projection, index, status, and source retrieval.

## Validation Commands

```text
uv run pytest -> all Python unit tests pass
scripts/pnpm.ps1 test -> all Node tests pass
scripts/test-document-delivery.ps1 -> disposable end-to-end path passes and cleans up
```

## Documentation Impact

- Architecture: no invariant change.
- ADR: record the internal service boundary used to reuse the Python runtime.
- User/operations: document development service configuration and public routes.

## Risks and Rollback

- Risk: synchronous development delivery can be slow for large files.
- Safe rollback or disable path: omit the internal service URL; existing knowledge-base and retrieval components remain usable independently.

## Result

- Implemented: narrow authenticated internal Python delivery service, public multipart document routes, durable delivery jobs, default structure projection, BM25 indexing, scoped listing/status, and immutable source download.
- Commands run and outcomes: `uv run pytest -q` (74 passed); pnpm lint/typecheck/test/build (35 passed, builds succeeded); `scripts/test-document-delivery.ps1` passed the disposable upload-to-index path, retry identity, source retrieval, tenant isolation, and cleanup checks.
- Remaining issues: search response assembly, chunk preview/settings endpoints, and browser UI remain in Phase 9.
