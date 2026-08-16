# Implement Task Prompt

Implement the active work item at `{{WORK_ITEM_PATH}}`.

Before editing, read `AGENTS.md`, the work item, only its required architecture/ADRs, and the affected code/tests. Confirm the current tree so user changes are preserved.

Rules:

- Stay inside stated scope and implement the smallest coherent vertical slice.
- Treat `SourceFile`, canonical knowledge, and `Evidence` as authoritative; keep indexes rebuildable.
- Keep Pi as the primary agent runtime and deterministic concerns outside the agent.
- Put provider behavior behind adapters and read secrets only from root `.env`.
- Use root `uv` `.venv`; keep dependencies in project manifests/locks.
- Use only project-owned WSL Docker Compose and `.runtime/` data.
- Add migrations for schema changes and make ingestion/indexing retry-safe.
- Write concise production code, comments, and docs.

Run focused tests, then every broader suite required by the work item. Never run live-model tests implicitly. Update the work item completion record and `docs/project/STATUS.md` with factual results.

Final report: `Implemented`, `Tests`, `Remaining issues`. Do not claim completion if the acceptance path was not verified.

