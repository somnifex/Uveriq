# TASK-0006: Canonical Database Baseline

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Select migration tooling and prove a reproducible PostgreSQL schema baseline from an empty project database.

## Scope

- In: migration framework, connectivity, initial metadata/version table, clean apply verification.
- Out: Phase 1 domain tables, manual-only database mutations, graph schema.

## Non-Goals

- No canonical domain implementation yet.

## Dependencies

- `TASK-0002` or `TASK-0003` based on migration runtime; `TASK-0005`.

## Relevant Documents

- `AGENTS.md`
- `docs/architecture/DATA_MODEL.md`
- `docs/engineering/TESTING.md`

## Acceptance Criteria

- [x] migrations apply from an empty project database and are repeatable.
- [x] integration tests cannot target an undeclared host database.
- [x] migration tooling decision is documented.

## Tests

- Project-local PostgreSQL integration migration test.

## Result

- Added a locked Alembic, SQLAlchemy, and psycopg migration runtime with a baseline metadata revision.
- Added explicit integration target validation and a disposable Compose migration tool.
- Verified with `uv run pytest`, Alembic offline SQL generation, and `scripts/test-migrations.ps1` against two clean PostgreSQL lifecycles.
