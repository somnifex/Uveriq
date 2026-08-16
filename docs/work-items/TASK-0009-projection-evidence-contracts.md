# TASK-0009: Projection and Evidence Contracts

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Define reproducible chunk projections and canonical evidence spans while preserving the `Chunk != Evidence` boundary.

## Context to Load

- `AGENTS.md`
- this work item
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/DATA_MODEL.md`
- `docs/architecture/INGESTION.md`
- `docs/architecture/RETRIEVAL.md`
- `docs/adr/0004-authoritative-document-schema.md`

## Scope

- In: ingestion-profile identity, chunk projections, chunks and node spans, evidence and evidence node spans, Python value contracts, PostgreSQL migration.
- Out: chunking algorithms, evidence extraction, embeddings, indexes, citations, search execution, and graph relationships.

## Non-Goals

- No chunk or evidence content is generated in this task.
- No finder score is stored as evidence.

## Dependencies and Decisions

- Prerequisites: `TASK-0008`.
- Existing ADRs: ADR-0004 defines authoritative canonical nodes.
- New decision required: exact projection and evidence provenance schema in ADR-0005.

## Implementation Notes

Profiles and projections carry versions and configuration hashes. Chunk spans and evidence spans reference canonical nodes with ordered half-open character ranges. Derived projection children may cascade with their projection; evidence prevents silent removal of supporting canonical nodes.

## Acceptance Criteria

- [x] `Chunk` and `Evidence` are distinct types and tables with separate span tables.
- [x] projection identity records profile, algorithm, and configuration versions for deterministic retries.
- [x] every span references a canonical node and has a valid ordered character range.
- [x] chunks are ordered per projection and evidence spans are ordered per evidence record.
- [x] empty and repeated migration paths pass against project PostgreSQL.

## Test Requirements

- Required suites: unit, integration.
- Intentionally excluded suites and reason: live-model and e2e behavior starts with ingestion and retrieval implementations.

## Implementation Plan

1. Add domain contracts and ADR-0005.
2. Add migration and validate retry keys, ranges, and canonical provenance in PostgreSQL.

## Validation Commands

```text
uv run pytest -> projection and evidence value invariants pass
scripts/test-migrations.ps1 -> schema and provenance constraints pass on clean PostgreSQL
```

## Documentation Impact

- Architecture: no invariant change.
- ADR: ADR-0005.
- User/operations: migration head advances.

## Risks and Rollback

- Risk: storing only flattened locations would prevent multi-node evidence reconstruction.
- Safe rollback or disable path: downgrade removes only Phase 1 projection/evidence tables.

## Result

- Implemented: explicit Python profile/projection/chunk/evidence value contracts, separate typed span owners, ADR-0005, and migration `0003_projection_evidence`.
- Commands run and outcomes: `uv run pytest` passed 20 tests; offline Alembic generation passed; `scripts/test-migrations.ps1` passed real provenance, retry-key, range, and restrictive evidence checks across two empty database lifecycles; full non-Docker regression and builds passed.
- Remaining issues: later repositories must transactionally verify that each referenced node belongs to the declared canonical document; chunk/evidence generation is intentionally deferred.
