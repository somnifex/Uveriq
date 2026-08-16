# TASK-0002: Python uv Baseline

Status: DONE  
Owner: Codex  
Updated: 2026-08-15

## Objective

Create the root `uv` project, repair/recreate the repository-local `.venv`, lock dependencies, and run a deterministic Python smoke test.

## Scope

- In: `pyproject.toml`, `uv.lock`, `.venv`, Python package/test skeleton, repository-local caches.
- Out: Docling, ingestion behavior, live providers, databases, and Docker.

## Non-Goals

- No parsing or RAG domain code.

## Dependencies

- `TASK-0001`

## Relevant Documents

- `AGENTS.md`
- `docs/engineering/LOCAL_ENV.md`
- `docs/engineering/TESTING.md`

## Acceptance Criteria

- [x] `uv sync` succeeds without global Python changes.
- [x] `uv run pytest` passes without network or Docker.
- [x] lockfile and manifests are tracked; environment and caches are ignored.

## Tests

- Unit smoke test through `uv run pytest`.

## Result

- Implemented: added the root `uv` manifest and lockfile, a minimal `pi_rag` package, and a deterministic unit smoke test; synchronized the repository-local `.venv`.
- Commands run and outcomes: `uv sync` succeeded; `uv run python --version` reported Python 3.12.10; `uv run pytest` passed 1 test; direct `.venv/Scripts/python.exe --version` succeeded.
- Remaining issues: TypeScript workspace setup belongs to `TASK-0003`.