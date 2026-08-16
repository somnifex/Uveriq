# TASK-0017: Parent-Child Projection and Preview

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Complete Phase 3 with reproducible parent-child chunks and a tenant-scoped read-only preview that exposes exact canonical spans.

## Scope

- In: parent/child chunk schema, bounded parent and overlapping child windows, transactional relationship persistence, preview DTO/repository, shared TypeScript wire contract, disposable integration verification.
- Out: HTTP authentication/UI, search indexing, model tokenizers, semantic chunking, and evidence generation.

## Dependencies

- `TASK-0016`
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/INGESTION.md`
- `docs/architecture/DATA_MODEL.md`
- `docs/adr/0005-projection-evidence-provenance.md`

## Acceptance Criteria

- [x] every child belongs to exactly one parent in the same projection.
- [x] parent and child budgets are validated and child overlap is deterministic.
- [x] all contents reconstruct from ordered canonical spans.
- [x] retry returns the same hierarchy without duplicate records.
- [x] preview includes hierarchy, content, token count, and source locations with tenant isolation.
- [x] migration is repeatable on empty disposable PostgreSQL.

## Tests

- unit, integration, migration, and shared-contract tests.

## Status

- Implemented: migration `0006_parent_child_chunks`, parent/child domain and wire contracts, bounded hierarchical chunking, transactional relationship persistence, tenant-safe preview with source locations, and disposable integration coverage.
- Tests: 58 Python tests and 15 Node tests passed; parent-child integration passed hierarchy, retry, reconstruction, preview, and tenant checks; migration integration passed repeated empty lifecycles; lint, typecheck, and production builds passed.
- Remaining issues: preview is a service/contract boundary and will be exposed through the authenticated API/UI in Phase 9.
