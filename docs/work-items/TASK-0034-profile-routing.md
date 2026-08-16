# TASK-0034: Profile Routing and Stage Decomposition Boundary

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Remove the hardcoded `default-structure` profile from delivery and introduce a replaceable profile-routing boundary, while leaving synchronous execution intact until worker extraction.

## Scope

- In: a `ProfileRouter` protocol and a deterministic `DefaultProfileRouter` preserving current behavior; delivery wires the router instead of an inline `ProfileSpec`.
- Out: asynchronous worker decomposition, automatic retry queues, reindex/UI, KB default / document override persistence.

## Acceptance Criteria

- [x] Delivery selects its ingestion profile through a `ProfileRouter` boundary, not an inline constant.
- [x] The default router preserves the existing `default-structure` / `STRUCTURE_AWARE` / `max_tokens=320` behavior.
- [x] Existing upload-to-search E2E behavior is unchanged.

## Result

- Implemented: `ProfileRouter` protocol and `DefaultProfileRouter` in `src/pi_rag/profiles.py`; `DeliveryCoordinator` accepts an optional `profile_router` and falls back to the prior spec when absent; `build_runtime` injects `DefaultProfileRouter`.
- Commands run and outcomes: Python suite green (`uv run --frozen pytest`); delivery unit tests pass.
- Remaining issues: asynchronous stage jobs, per-stage manifest/readiness columns, and KB default / document override persistence remain deferred per ADR-0008 ("later worker extraction").
