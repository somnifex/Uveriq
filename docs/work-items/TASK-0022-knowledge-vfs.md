# TASK-0022: Scoped Knowledge VFS

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Expose a bounded, read-only logical view of authorized canonical knowledge to Pi's AUTO and DEEP routes.

## Scope

- In: strict logical paths, `kb_list`, `kb_find`, `kb_grep`, `kb_read`, `kb_inspect`, PostgreSQL canonical reads, tenant/knowledge-base scope, Pi tool schemas, bounded outputs, safe metadata, unit and disposable integration tests.
- Out: host filesystem access, source mutation, unrestricted SQL, graph traversal, generated summaries, ACL decisions by the model, live-model execution.

## Dependencies

- `TASK-0021`
- `docs/architecture/RETRIEVAL.md`
- `docs/architecture/SYSTEM.md`
- `docs/adr/0005-projection-evidence-provenance.md`

## Acceptance Criteria

- [x] all five Knowledge VFS operations use strict logical paths and never accept host paths.
- [x] every canonical read is scoped by caller-owned tenant and knowledge-base identity.
- [x] list, find, grep, and read results have enforced item and content bounds.
- [x] `kb_read` returns canonical content with document/node identity and source location.
- [x] `kb_inspect` returns safe metadata without document bodies or storage credentials.
- [x] Pi exposes the tools only to AUTO/DEEP routes and the model cannot supply scope.
- [x] disposable integration verifies authorized reads and cross-tenant/knowledge-base denial.

## Tests

- Node unit/runtime tests, disposable PostgreSQL integration, full lint, typecheck, tests, and builds.

## Status

- Complete. The strict logical tree reads ready canonical documents and nodes through tenant/knowledge-base-scoped PostgreSQL queries; Pi AUTO/DEEP routes expose all five bounded tools, while FAST does not. Disposable integration proves canonical reads and cross-scope denial.
