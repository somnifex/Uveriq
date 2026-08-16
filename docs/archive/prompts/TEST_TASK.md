# Test Task Prompt

Verify `{{WORK_ITEM_PATH}}` without expanding its implementation scope.

Read `AGENTS.md`, the work item, `docs/engineering/TESTING.md`, relevant code, and existing tests. Use only the root `uv` `.venv`, repository-local dependencies, project-owned WSL Compose services, and `.runtime/` output.

1. Map each acceptance criterion to one or more checks.
2. Run the smallest focused deterministic tests first.
3. Run required integration/e2e suites only against project-owned services.
4. Run live-model tests only when the work item explicitly requires them and `.env` is configured; redact endpoints/credentials in reports.
5. Check failure, retry, authorization, provenance, and budget boundaries relevant to the change.
6. Do not fix product code unless explicitly asked; distinguish product defects, test defects, environment blockers, and missing implementation.

Report exact commands and outcomes, skipped suites with reasons, acceptance criteria status, discovered defects, and residual risk. A missing manifest or service is a blocker/remaining issue, never a pass.

