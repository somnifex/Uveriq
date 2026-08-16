# Plan Task Prompt

Plan `{{WORK_ITEM_PATH}}` without implementing it.

Read `AGENTS.md`, the work item, its explicitly required architecture/ADRs, and the relevant existing code/tests. Do not read unrelated documentation.

Produce or refine the work item so it contains:

- one observable goal
- explicit in-scope and out-of-scope items
- prerequisites and unresolved decisions
- concrete file/component changes in dependency order
- acceptance criteria that can be demonstrated
- unit, integration, live-model, and e2e test impact
- provenance, authorization, idempotency, migration, and failure concerns where relevant
- safe rollback/disable path
- documentation and ADR impact

Prefer the smallest vertical slice. Do not propose a broad replacement codebase or speculative abstractions. If a durable decision is required, draft a short ADR and mark implementation blocked on its acceptance; otherwise leave source files unchanged.

End with: `Plan`, `Acceptance criteria`, `Verification`, and `Open decisions`.

