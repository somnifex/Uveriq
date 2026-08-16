# TASK-0016: Versioned Profiles and Structure-Aware Projection

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Create tenant-safe, versioned ingestion profiles and use a structure-aware chunker that preserves canonical node boundaries whenever they fit the configured budget.

## Scope

- In: idempotent profile creation/version allocation, profile lookup through the existing projection repository, structural node packing, fixed-window splitting only for oversized nodes, exact spans, unit and disposable integration tests.
- Out: semantic/model tokenizers, parent-child hierarchy, tables-specific heuristics, UI preview, indexing, and model calls.

## Dependencies

- `TASK-0015`
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/INGESTION.md`
- `docs/architecture/DATA_MODEL.md`
- `docs/adr/0005-projection-evidence-provenance.md`

## Acceptance Criteria

- [x] identical profile configuration returns one version; changed configuration creates the next version.
- [x] tenant isolation is checked before profile creation.
- [x] normal nodes are not split and are packed within the token budget.
- [x] oversized nodes split deterministically with exact reconstructable spans.
- [x] projection retry remains idempotent under the structure-aware chunker identity.

## Tests

- unit algorithm tests and disposable PostgreSQL integration.

## Status

- Implemented: canonical JSON profile identity, serialized tenant-scoped version allocation, idempotent profile reuse, structure-boundary packing, deterministic oversized-node fallback, and exact projection spans.
- Tests: 53 Python tests passed; disposable profile/structure integration passed version reuse/increment, tenant isolation, projection retry, and span reconstruction; Node lint/typecheck, 14 tests, and production builds passed.
- Remaining issues: parent-child projections and chunk preview are the remaining planned Phase 3 capabilities.
