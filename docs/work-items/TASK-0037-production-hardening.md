# TASK-0037: Production Hardening — Identity, RBAC, Observability, Rate Limiting

Status: DONE
Owner: unassigned
Updated: 2026-08-15

## Objective

Close audit P1-6, P2-2, and P2-3 on the existing Fastify control plane and Python delivery runtime without rewriting the architecture or introducing a second agent framework.

## Scope

- In: swappable identity boundary resolving subject/tenant/roles with `StaticBearerAuthenticator` retained as the dev fallback; centralized role authorization on KB/document/source/tool queries; minimal safe audit events; structured redacting logger with request_id/agent_run_id correlation; per-principal token-bucket rate limiter; batched evidence materialization (N+1 fix); connection-pool/statement-timeout baselines.
- Out: real organization identity provider implementation (OIDC/SSO), durable audit/trace store, distributed telemetry/OTel export, streaming upload, async worker-ization (still deferred per ADR-0008).

## Acceptance Criteria

- [x] Authenticator boundary resolves an `ApiPrincipal` (subject/tenant/roles); tenant scope remains server-owned; static bearer returns an admin principal for local/dev.
- [x] All KB/document/source/job/projection/search/tool routes enforce a role gate before forwarding; viewer principals are denied mutating actions with a 403 and an audit event.
- [x] Audit events (`auth.succeeded`, `auth.denied`, `kb.created`, `document.uploaded`, `source.downloaded`) carry correlation IDs and never credentials/content/reasoning.
- [x] `logger: false` replaced by a structured redacting logger; every request gets a request_id (echoed from `x-request-id`) and agent routes get an agent_run_id, both threaded into logs and the response `meta`.
- [x] Logger redacts secret-shaped keys, bearer tokens, and URL credentials; never logs chain-of-thought or full document content.
- [x] Per-principal rate limiter returns 429 with `retry-after` when the budget is exhausted.
- [x] Evidence materialization issues one context query and one spans query for N chunks (was N each); integrity and retry-idempotency invariants preserved.
- [x] Default tests remain deterministic and offline; live-model validation explicitly excluded.

## Result

- Implemented: ADR-0014; `ApiPrincipal`/`canPerform`/`StaticBearerAuthenticator` role model in `apps/control-plane/src/auth.ts`; `DefaultLogger`/`ConsoleLoggerSink`/redaction/`resolveRequestId`/`newAgentRunId`/`fingerprintToken` in `apps/control-plane/src/logging.ts`; `AuditSink`/`LoggingAuditSink`/`InMemoryAuditSink` in `apps/control-plane/src/audit.ts`; `TokenBucketRateLimiter` in `apps/control-plane/src/rate-limit.ts`; full wiring (correlation hooks, RBAC, audit, rate limit, correlated response meta) in `apps/control-plane/src/app.ts`; console logger sink in `apps/control-plane/src/server.ts`; batched `PostgresEvidenceRepository.materialize` in `src/pi_rag/evidence_postgres.py`.
- Commands run and outcomes: `uv run --frozen pytest` — 152 passed; `scripts/pnpm.ps1` lint/typecheck/test (65)/build — passed; `scripts/verify-project.ps1` — passed; `scripts/test-evidence-citations.ps1`, `scripts/test-migrations.ps1`, `scripts/test-knowledge-api.ps1`, `scripts/test-document-delivery.ps1` — all passed (Docker `pi-rag-dev`, cleaned up afterward).
- Remaining issues: a real organization identity provider (OIDC/JWT verifier or SSO) is the next production increment of the same `ApiAuthenticator` boundary; durable audit/trace persistence and OTel export remain deferred (P2-2 persistence scope); streaming upload and async worker-ization remain deferred per ADR-0008; rate-limit state is in-memory and per-process (sufficient for the single-node dev model, needs a shared store for multi-node production).
