# Testing Strategy

## Test Classes

| Class | Default run | Network | Docker | Credentials |
|---|---:|---:|---:|---:|
| Unit | Yes | No | No | No |
| Integration | No | Project-local only | WSL Compose | No by default |
| Live model | No | Configured endpoints only | Optional | Root `.env` |
| E2E | No | Only declared dependencies | WSL Compose | Explicit |

Live-model tests must have an explicit marker/command and must never run with the default unit suite.

## Environment

- Run Python commands through root `uv`, normally `uv run pytest`.
- Use `.venv` created by `uv`; do not fall back to global Python.
- Store caches, logs, generated fixtures, reports, and temporary files under `.runtime/` or runner-managed project paths.
- Start infrastructure only with the project Compose file; use the `uveriq-dev` project name and its disposable `tmpfs` service data.
- Never target unrelated host or Docker services.

## Required Coverage by Concern

### Ingestion

- parser/canonical mapping and provenance
- profile selection and chunk boundaries
- retry/idempotency and version changes
- partial failure and publication behavior
- projection-to-canonical referential integrity

### Retrieval

- BM25/vector fusion and deterministic deduplication
- graph results resolving to evidence
- Knowledge VFS authorization and read limits
- rerank/provider degradation
- stable `results`, `citations`, and `source_files` contract

### Security and privacy

- tenant/knowledge-base isolation
- source access authorization
- secret redaction
- bounded agent tools and budgets

## Reporting

Record the exact command, outcome, and any intentionally skipped suite in the active work item or handoff. A command that cannot run because its manifest or service is not implemented is a remaining issue, not a passing test.
