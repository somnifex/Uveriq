# TASK-0005: Project Docker Infrastructure

Status: DONE  
Owner: Codex  
Updated: 2026-08-15

## Objective

Define project-owned WSL Compose services for PostgreSQL, OpenSearch, and S3-compatible object storage with health checks and disposable test state.

## Scope

- In: pinned commercially usable images, project-scoped names, health checks, resource limits, ephemeral `tmpfs` data, start/stop documentation.
- Out: schemas, search mappings, buckets used by business code, Apache AGE if it blocks the baseline.

## Non-Goals

- Do not install host services or modify unrelated Docker resources.

## Dependencies

- `TASK-0001`, `TASK-0004`; usable WSL Docker access.

## Relevant Documents

- `AGENTS.md`
- `docs/architecture/SYSTEM.md`
- `docs/engineering/LOCAL_ENV.md`

## Acceptance Criteria

- [x] Compose config validates and all three services become healthy.
- [x] service data is non-persistent and no Docker named volume is created.
- [x] scoped `down` stops only this project.
- [x] image license and AGE deferral decisions are recorded.

## Tests

- Compose config validation and project-scoped integration health checks.

## Decision Update

- The user explicitly made development infrastructure test-only and removed the persistence requirement.
- Service state uses container `tmpfs`; `down` must discard it and must not create a named volume.
- ADR-0002 supersedes the persistence portion of ADR-0001.

## Result

- Implemented: pinned, resource-limited PostgreSQL, OpenSearch, and SeaweedFS services under the fixed `pi-rag-dev` project; all service data uses `tmpfs`; added scoped lifecycle and integration-test scripts.
- Commands run and outcomes: Compose config validation passed; two complete start cycles reached three healthy services; SQL, OpenSearch HTTP, and S3 HTTP checks passed; a PostgreSQL marker was absent after scoped `down` and restart; no named volume or residual project container remained.
- Remaining issues: database schema and migration behavior belong to `TASK-0006`.
