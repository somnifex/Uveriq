# TASK-0011: Idempotent Source Retention

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Retain one uploaded byte sequence under an immutable object key and idempotently create its logical document, document version, and source-file metadata.

## Context to Load

- `AGENTS.md`
- this work item
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/INGESTION.md`
- `docs/architecture/DATA_MODEL.md`
- `docs/adr/0001-local-infrastructure-images.md`
- `docs/adr/0004-authoritative-document-schema.md`

## Scope

- In: `ObjectStore` boundary, S3-compatible adapter, source-retention service, PostgreSQL repository transaction, original filename migration, unit fakes, project-local PostgreSQL + SeaweedFS integration proof.
- Out: HTTP upload endpoint, parsing, jobs, chunking, model calls, and source download authorization.

## Non-Goals

- No source file is parsed or made searchable.
- No object is overwritten or deleted.

## Dependencies and Decisions

- Prerequisites: `TASK-0008`, `TASK-0010`.
- Existing decisions: object storage is replaceable behind `ObjectStore`; source and canonical data are authoritative.
- New decision required: none; use content-addressed immutable keys and existing S3-compatible infrastructure.

## Implementation Notes

Require a tenant-scoped knowledge base and a nonempty logical external key. Compute SHA-256 before writing. Use `sources/{tenant_id}/{knowledge_base_id}/{sha256}` as the immutable key. Lock the logical document while allocating a positive version number and keep `DocumentVersion` plus `SourceFile` in one transaction.

## Acceptance Criteria

- [x] identical retries return the same document version and source file without duplicate rows or objects.
- [x] different bytes for the same logical document create the next version and a new immutable object.
- [x] source checksum is identical in the object metadata, document version, and source-file row.
- [x] a tenant cannot retain a source into another tenant's knowledge base.
- [x] unit tests use no Docker/network and integration uses only project PostgreSQL and SeaweedFS.

## Test Requirements

- Required suites: unit, integration.
- Intentionally excluded suites and reason: parsing/search e2e and live models are later work.

## Implementation Plan

1. Add the boundary, service, repository, migration, and deterministic unit fakes.
2. Verify two retries plus a changed-content version against real disposable PostgreSQL and SeaweedFS.

## Validation Commands

```text
uv run pytest -> retention behavior passes with fakes
scripts/test-source-retention.ps1 -> real DB/object integration is idempotent and tenant-scoped
```

## Documentation Impact

- Architecture: none.
- ADR: none.
- User/operations: add one opt-in source-retention integration command.

## Risks and Rollback

- Risk: an object can remain orphaned if database persistence fails after immutable upload.
- Safe rollback or disable path: orphan reconciliation is deferred; immutable objects are never overwritten or automatically deleted.

## Result

- Implemented: S3-compatible `ObjectStore`, Boto3 adapter, tenant preauthorization, content-addressed retention service, document-locked PostgreSQL repository transaction, original filename migration, and disposable integration harness.
- Commands run and outcomes: `uv run pytest` passed 28 tests; `scripts/test-source-retention.ps1` passed retry, version, checksum, object-count, and cross-tenant checks on real PostgreSQL/SeaweedFS; `scripts/test-migrations.ps1` passed both empty lifecycles; full non-Docker regression and builds passed.
- Remaining issues: a database failure after immutable upload can leave an orphan object for a later reconciliation job; parsing and retryable job orchestration are intentionally deferred.
