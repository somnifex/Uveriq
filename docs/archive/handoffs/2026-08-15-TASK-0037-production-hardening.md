# Phase 9 Handoff — Production Hardening

Date: 2026-08-15
Work item: `TASK-0037`
Status: done

## Completed

- **Identity / RBAC** (`TASK-0037`, ADR-0014): introduced a swappable `ApiAuthenticator` boundary resolving an `ApiPrincipal` (subject/tenant/roles). `StaticBearerAuthenticator` is retained as the dev fallback (returns an admin principal). A centralized `canPerform` role gate (`admin`/`member`/`viewer`) is enforced on every KB/document/source/job/projection/search/tool route before forwarding; viewer principals are denied mutating actions with `403 forbidden` plus an audit event. The server-owned tenant scope invariant from ADR-0008 is preserved. Files: `apps/control-plane/src/auth.ts`.
- **Observability** (`TASK-0037`): replaced `logger: false` with `DefaultLogger` (structured JSON + `ConsoleLoggerSink`). Every request gets a `request_id` (echoed from `x-request-id`, generated otherwise); agent routes also get an `agent_run_id`. Both are attached to the log context, threaded into internal delivery calls and the response `meta.request_id`. A single redaction layer strips secret-shaped keys, bearer tokens, and URL credentials; chain-of-thought and full document content are never logged. Files: `apps/control-plane/src/logging.ts`, `apps/control-plane/src/app.ts`, `apps/control-plane/src/server.ts`.
- **Audit events**: `auth.succeeded`, `auth.denied`, `kb.created`, `document.uploaded`, `source.downloaded` carry correlation IDs, subject, tenant, action, target, and outcome — never credentials, content, or reasoning. Files: `apps/control-plane/src/audit.ts`.
- **Reliability / performance** (`TASK-0037`): added a per-principal in-memory token-bucket rate limiter (configurable; safe defaults) on mutating and search routes returning `429` with `retry-after`. Fixed the evidence materialization N+1: `PostgresEvidenceRepository.materialize` now issues one batched context query and one batched spans query for N chunks (previously N of each) and batch-inserts evidence spans via `executemany`, while preserving the canonical-span reconstruction invariant, the version-consistency invariant, and retry idempotency. Files: `apps/control-plane/src/rate-limit.ts`, `src/uveriq/evidence_postgres.py`.

## Verified

- `uv run --frozen pytest` — 152 passed (was 150; +2 evidence-batching tests).
- `scripts/pnpm.ps1` lint, typecheck, test (65), build — passed (was 49 tests; +16).
- `scripts/verify-project.ps1` — full static/unit/build passed.
- `scripts/test-evidence-citations.ps1` — passed; batched evidence path against real PostgreSQL, including retry idempotency and cross-tenant denial.
- `scripts/test-migrations.ps1` — clean upgrade and replay to `0012_entity_mentions_aliases` passed.
- `scripts/test-knowledge-api.ps1` — authenticated knowledge API against real PostgreSQL passed (RBAC + correlation + audit end to end).
- `scripts/test-document-delivery.ps1` — passed (upload/list/source path under the new boundary).

## Current State

- The control plane now authenticates a principal (not just a token), authorizes by role, correlates every request, and emits safe audit events.
- Evidence materialization is no longer N+1; the integrity and idempotency contracts are unchanged.
- Delivery semantics (synchronous, source-retain → canonicalize → profile → project → paired lexical/vector → atomic publish) are untouched.

## Next Steps

1. **Phase 10** — evaluation and supply-chain closure: golden datasets (exact/natural/ambiguous/no-answer, multi-version, multi-tenant, PDF/table, hybrid, agent gap, graph/VFS, citation/source), deterministic CI subset + an explicitly-selected live-model gate, browser E2E, SBOM/third-party notices, model license gate.
2. Real organization identity provider (OIDC/JWT verifier or SSO) behind the existing `ApiAuthenticator` boundary; token lifecycle (expiry/rotation/revocation).
3. Durable audit/trace persistence and OTel/metrics export (P2-2 persistence scope); the in-memory audit/log/rate-limit state must move to a shared store for multi-node production.
4. Wire a real LLM graph extractor into delivery and version-scope `graph_projection_generations` against the publication manifest (deferred from Phase 7).

## Safety Notes

- Default suites stay deterministic and offline; no real model was called.
- Docker commands remained scoped to `uveriq-dev`; every integration wrapper cleaned up afterward.
- `.env` stayed ignored and unprinted; secrets were never logged (verified by the redaction unit tests and the capability/audit tests).
