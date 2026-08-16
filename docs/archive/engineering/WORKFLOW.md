# Engineering Workflow

## Unit of Work

All non-trivial changes start from one `docs/work-items/TASK-*.md` copied from the template. The work item owns scope, acceptance criteria, required context, tests, and status. Do not use chat history as the only specification.

## Lifecycle

1. **Select**: choose the smallest roadmap item with clear prerequisites.
2. **Inspect**: read `AGENTS.md`, the active work item, relevant architecture/ADRs, existing code, and tests.
3. **Plan**: list concrete file changes, risks, and verification. Resolve material design choices with an ADR before implementation.
4. **Implement**: make the smallest coherent change; avoid unrelated refactors and speculative abstractions.
5. **Verify**: run focused tests first, then the applicable broader suite. Keep all output under the repository.
6. **Review**: check behavior, security, provenance, migration/idempotency, failure paths, and documentation drift.
7. **Close**: update the work item and `docs/project/STATUS.md`; add a handoff only when work continues in another session.

## Status Values

```text
PROPOSED -> READY -> IN_PROGRESS -> REVIEW -> DONE
                         |
                         +-> BLOCKED
```

Only one task should be the active implementation task unless parallel work is explicitly coordinated.

## Change Rules

- Preserve user changes and inspect the current tree before editing.
- Keep commits/work items narrowly scoped once Git is initialized.
- Add dependencies only through project manifests and lockfiles.
- Schema changes require reproducible migrations.
- External providers stay behind adapters and use root `.env` configuration.
- Update an architecture document only when its contract or invariant changes.
- Record durable, non-obvious decisions in `docs/adr/`; do not create ADRs for routine code choices.

## Definition of Done

- Acceptance criteria are demonstrated, not merely asserted.
- Relevant unit/integration/live/e2e checks are recorded with exact commands and outcomes.
- Failure and retry behavior is covered where relevant.
- Source-to-citation or upload-to-search path is verified for retrieval/ingestion changes.
- Secrets, generated data, and local environments remain untracked.
- The work item and project status accurately describe remaining work.
