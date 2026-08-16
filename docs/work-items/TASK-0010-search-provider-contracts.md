# TASK-0010: Search and Provider Contracts

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Close Phase 1 with backend-neutral search response contracts and replaceable embedding, rerank, LLM, and vision provider interfaces.

## Context to Load

- `AGENTS.md`
- this work item
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/SYSTEM.md`
- `docs/architecture/RETRIEVAL.md`
- `docs/architecture/DATA_MODEL.md`

## Scope

- In: Python search value contracts, matching shared TypeScript API contracts, safe trace metadata, provider request/result values, provider protocols, classified provider errors.
- Out: HTTP search endpoint, provider adapters, real model calls, retrieval algorithms, authentication, and UI.

## Non-Goals

- Contracts contain no OpenSearch, database, or vendor-specific response objects.
- Provider protocols do not own retry policy, budgets, ACL, or persistence.

## Dependencies and Decisions

- Prerequisites: `TASK-0008`, `TASK-0009`.
- Existing decisions: `SYSTEM.md` defines the stable response envelope and provider boundaries.
- New decision required: none; this task implements existing architecture.

## Implementation Notes

Use snake_case wire fields: `query`, `results`, `citations`, `source_files`, and `meta`. Results are document-level, citations reference evidence IDs, source descriptors remain separate, and traces expose only safe execution metadata.

## Acceptance Criteria

- [x] Python and TypeScript expose the same stable search envelope and route modes.
- [x] document results, evidence citations, and source files remain distinct types.
- [x] safe traces contain tool/status/duration/count data but no hidden reasoning.
- [x] four provider protocols use provider-neutral request/result values.
- [x] provider failures distinguish retryable and permanent classes without carrying credentials.

## Test Requirements

- Required suites: unit.
- Intentionally excluded suites and reason: integration/live-model/e2e require later adapters and retrieval execution.

## Implementation Plan

1. Add shared Python and TypeScript search contracts with representative serialization tests.
2. Add provider-neutral protocols, result values, and error classification tests.

## Validation Commands

```text
uv run pytest -> Python contracts and provider boundaries pass
scripts/pnpm.ps1 test/typecheck/build -> shared API contracts compile and consumers remain isolated
```

## Documentation Impact

- Architecture: none.
- ADR: none.
- User/operations: none until the search endpoint exists.

## Risks and Rollback

- Risk: over-specific fields could couple clients to one retrieval backend.
- Safe rollback or disable path: contracts are additive and have no runtime side effects.

## Result

- Implemented: matching Python and shared TypeScript search contracts, deterministic JSON wire serialization, safe trace fields, four provider-neutral protocols, and classified provider errors.
- Commands run and outcomes: `uv run pytest` passed 24 tests; Node tests passed 14; lint, typecheck, control-plane build, and Next production build passed through `scripts/verify-phase0.ps1`.
- Remaining issues: HTTP search behavior, provider adapters, budgets, and retrieval execution belong to later phases.
