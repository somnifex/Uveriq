# TASK-0004: Configuration and Secrets Boundary

Status: DONE  
Owner: Codex  
Updated: 2026-08-15

## Objective

Implement validated server-side configuration for database, search, object storage, embedding, rerank, LLM, and optional vision capabilities.

## Scope

- In: typed config loading, redacted errors, optional vision availability, deterministic tests, `.env.example` alignment.
- Out: provider HTTP adapters and live model calls.

## Non-Goals

- No credentials in client bundles, logs, fixtures, or snapshots.

## Dependencies

- `TASK-0002`, `TASK-0003`

## Relevant Documents

- `AGENTS.md`
- `docs/architecture/SYSTEM.md`
- `docs/engineering/TESTING.md`

## Acceptance Criteria

- [x] required settings fail fast with field-specific, secret-free errors.
- [x] missing vision endpoint/key disables vision without blocking startup.
- [x] unit tests use synthetic values and no network.

## Tests

- Unit tests for valid, missing, optional, and redacted configuration paths.

## Result

- Implemented: added typed server configuration for database, OpenSearch, object storage, embedding, rerank, LLM, and optional vision; root `.env` loading; field-specific redacted errors; and redaction-safe secret values.
- Commands run and outcomes: 8 Node tests passed with synthetic data and no network; lint, workspace typecheck, frozen offline install, Fastify/Next builds, and the Python unit smoke test passed.
- Remaining issues: provider adapters and live calls remain out of scope; project-owned infrastructure belongs to `TASK-0005`.