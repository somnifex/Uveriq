# TASK-0008: Authoritative Document Contracts

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Define and persist the authoritative knowledge-base, document-version, source-file, and canonical-document identities without introducing ingestion behavior.

## Context to Load

- `AGENTS.md`
- this work item
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/DATA_MODEL.md`
- `docs/architecture/INGESTION.md`
- `docs/adr/0003-python-database-migrations.md`

## Scope

- In: Python domain value contracts; PostgreSQL tables for `KnowledgeBase`, `Document`, `DocumentVersion`, `SourceFile`, `CanonicalDocument`, and `DocumentNode`; stable idempotency and ordering constraints.
- Out: upload/parsing services, object-store writes, evidence, chunks, search contracts, API CRUD, and UI.

## Non-Goals

- No source bytes are accepted or parsed in this task.
- No derived index or graph schema is introduced.

## Dependencies and Decisions

- Prerequisites: `TASK-0006`, `TASK-0007`.
- Existing ADRs: ADR-0003 owns schema migrations in Python.
- New decision required: exact authoritative columns, uniqueness, and deletion behavior in ADR-0004.

## Implementation Notes

Use UUID identities, SHA-256 content keys, tenant-scoped knowledge-base slugs, version uniqueness per document, one source file per document version, reproducible canonical parser identity, and ordered canonical nodes. Authoritative foreign keys do not cascade-delete.

## Acceptance Criteria

- [x] all six concepts remain distinct in Python and PostgreSQL.
- [x] a document version is unique by both version number and source checksum within one document.
- [x] one source file belongs to exactly one document version and canonical nodes have deterministic order.
- [x] migration applies from an empty database and repeat application is a no-op.
- [x] invalid hashes, sizes, version numbers, and node ordinals are rejected.

## Test Requirements

- Required suites: unit, integration.
- Intentionally excluded suites and reason: live-model and e2e require later ingestion/provider work.

## Implementation Plan

1. Record the authoritative relational decision and implement domain contracts.
2. Add one migration and verify relationships, constraints, empty apply, and repeat apply.

## Validation Commands

```text
uv run pytest -> domain invariants pass without network or Docker
scripts/test-migrations.ps1 -> empty PostgreSQL reaches head twice with authoritative relations intact
```

## Documentation Impact

- Architecture: no invariant change.
- ADR: ADR-0004.
- User/operations: migration head advances; existing migration command remains stable.

## Risks and Rollback

- Risk: premature derived-domain columns would couple later chunking and retrieval work.
- Safe rollback or disable path: Alembic downgrade removes only the six new tables.

## Result

- Implemented: six frozen Python domain contracts, ADR-0004, and migration `0002_authoritative_documents` with restrictive provenance relationships and stable retry keys.
- Commands run and outcomes: `uv run pytest` passed 13 tests; offline Alembic generation passed; `scripts/test-migrations.ps1` passed two empty-database lifecycles and real constraint checks; `scripts/verify-phase0.ps1` passed the full non-Docker regression and both builds.
- Remaining issues: ingestion transactions must later enforce equality between the version and source-file checksum; evidence and derived projections are intentionally deferred.
