# TASK-0007: Platform Health and Local Verification

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Provide one local verification flow for configuration, PostgreSQL, OpenSearch, and object storage readiness.

## Scope

- In: bounded health endpoint/command, dependency-specific status, safe diagnostics, local CI-equivalent commands.
- Out: model-provider live tests, ingestion, retrieval, UI, and automatic infrastructure mutation.

## Non-Goals

- Health checks must not expose credentials or document contents.

## Dependencies

- `TASK-0004`, `TASK-0005`, `TASK-0006`

## Relevant Documents

- `AGENTS.md`
- `docs/architecture/SYSTEM.md`
- `docs/engineering/TESTING.md`

## Acceptance Criteria

- [x] one documented command verifies all Phase 0 dependencies.
- [x] failures identify the unavailable dependency without leaking secrets.
- [x] default unit verification remains network- and Docker-free.

## Tests

- Unit failure-path tests and opt-in project-local integration health checks.

## Result

- Added a bounded `/health` contract and command covering configuration, PostgreSQL, OpenSearch, and object storage.
- Added dependency-specific failure codes with no raw exception or configuration value exposure.
- Added `scripts/verify-phase0.ps1`; its default path is network- and Docker-free, while `-Integration` opts into disposable project services.
- Verified the complete command: repository baseline, 6 Python tests, 13 Node tests, lint, typecheck, both builds, disposable infrastructure, clean database migrations, and live dependency health all passed.
