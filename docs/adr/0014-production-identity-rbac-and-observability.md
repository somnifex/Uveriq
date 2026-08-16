# ADR-0014: Production Identity, RBAC, and Observability Boundary

Status: accepted
Date: 2026-08-15

## Context

The current control plane authenticates every request with one static bearer token that maps directly to a single tenant (`apps/control-plane/src/auth.ts`). There is no user, role, or knowledge-base ACL, no token lifecycle, and no audit trail beyond the response itself. The control plane also runs with `logger: false`, so no request, retrieval, or agent events are persisted, and the correlation IDs already present on responses (`request_id`, `job_id`) do not flow into a durable log or trace. Finally, large multipart bodies are fully buffered and evidence materialization issues one query per chunk, which limits scale and invites resource exhaustion. These gaps are recorded as audit P1-6, P2-2, and P2-3 and block production use.

This phase does not rewrite the architecture. It hardens the existing Fastify control plane and Python delivery runtime in place, preserving the invariants in ADR-0008: the public API owns authentication, the internal Python service trusts the service credential plus a server-supplied tenant scope, and synchronous delivery stays the development execution model.

## Decision

### Identity boundary

- Introduce a swappable `ApiAuthenticator` boundary that resolves an `ApiPrincipal` carrying `subject`, `tenantId`, and `roles` from a credential. The principal is the only identity the request handlers see; the tenant scope remains server-owned and clients cannot submit it.
- Keep `StaticBearerAuthenticator` as the development fallback, now returning a principal with the configured subject/tenant and a default `member` role, so local and disposable-integration workflows keep working without an external identity provider.
- A real organization identity provider (OIDC/JWT verifier, SSO callback, etc.) is a future implementation of the same `ApiAuthenticator` interface, not a second auth path. Token lifecycle (expiry, rotation, revocation) belongs to that implementation; the control plane treats the principal as a short-lived, already-validated claim set.
- Roles are a small fixed set (`admin`, `member`, `viewer`) interpreted by an `AuthorizationPolicy`. RBAC checks are centralized so no handler reads roles directly.

### Authorization / ACL

- All KB, document, source-file, job, projection, search, and tool queries must carry the authenticated `tenantId`. KB-scoped resources additionally require the principal's role to permit the action: `viewer` reads, `member` writes and searches, `admin` manages. The internal Python service already enforces tenant/KB scope in SQL; the control plane enforces the role gate before forwarding.
- Authorization failures are recorded as audit events, not just HTTP errors.

### Audit events

- Record a minimal, safe audit event for security-relevant transitions: `auth.succeeded`, `auth.denied`, `kb.created`, `document.uploaded`, `source.downloaded`. Each event carries `request_id`, `agent_run_id` when present, `tenant_id`, `subject`, `action`, `target` (KB/document/source id), and `outcome`. Audit events never carry credentials, authorization headers, full document content, or model reasoning.

### Observability

- Replace `logger: false` with a structured redacting logger. Every request gets a `request_id` (generated or echoed from `x-request-id`) and, for agent routes, an `agent_run_id`, both attached to the log context and threaded into the internal delivery calls and the response `meta`.
- Logs are structured JSON with a fixed redaction layer that strips known secret-shaped fields (`authorization`, `api_key`, `token`, `*_secret_key`) and never logs chain-of-thought, full private document content, or object-store keys. Pi tool traces continue to record `tool`, `duration_ms`, `result_count`, `status`, and a safe input summary only.
- A lightweight in-memory request log / metrics counter records per-route counts, durations, and error classes for the `/health` and settings paths; it is not a distributed telemetry backend but gives a deterministic, observable baseline. Persistent SearchTrace and OTel export remain deferred (audit P2-2 scope) and are noted as remaining.

### Reliability / performance

- Add a per-principal in-memory rate limiter (token bucket) on mutating and search routes with configurable limits; the static fallback principal uses safe defaults. This bounds resource pressure from any single credential.
- Fix the evidence materialization N+1 in `evidence_postgres.py` by batching the chunk-context, span, and evidence-spans queries across all requested `chunk_ids` in one connection instead of one round-trip per chunk. The integrity invariant (chunk quote reconstructs from canonical spans; evidence spans match) is preserved.
- Tune the control-plane Postgres pools with statement timeouts and bounded `max`; the internal delivery service keeps its per-operation connections but each query carries a statement timeout. Set explicit timeout baselines for internal HTTP calls (already 10s/30s/120s by call type).
- Streaming upload and async worker-ization stay deferred per ADR-0008; the multipart `fileSize` limit is the current ceiling.

## Consequences

- The public API gains a real identity/RBAC boundary without changing the synchronous delivery model or introducing a second agent framework. Local development keeps working through the static fallback authenticator.
- Structured logs and correlation IDs make provider, retrieval, and agent failures diagnosable without exposing secrets or private content. The redaction layer is the single chokepoint for safe logging.
- Rate limiting and the N+1 fix improve headroom under concurrent single-tenant load; they are not a substitute for the async pipeline (P1-4) or distributed telemetry (P2-2 persistence), both of which remain explicitly deferred.
- The audit event set is minimal and additive; a durable audit store and a real identity provider implementation are the next production increments, recorded as remaining issues.

## Validation

- Deterministic unit tests cover: principal resolution and role gating for each route; audit event emission and redaction; rate-limit enforcement; the batched evidence query producing the same results and integrity checks as the per-chunk path; structured log redaction of secrets and correlation-id propagation.
- `uv run --frozen pytest`, `scripts/pnpm.ps1` lint/typecheck/test/build, and `scripts/verify-project.ps1` must pass. Live-model validation stays explicitly out of scope.
