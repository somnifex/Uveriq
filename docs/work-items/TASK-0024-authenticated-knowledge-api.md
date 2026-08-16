# TASK-0024: Authenticated Knowledge Base API

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Establish the authenticated tenant boundary and first user-facing knowledge-base API operations.

## Scope

- In: bearer workspace-key authentication, server-owned tenant scope, knowledge-base list/create contracts, PostgreSQL repository, stable error envelopes, unit and disposable integration tests.
- Out: user directory/SSO, document upload, ingestion execution, search, source download, UI pages, live-model calls.

## Dependencies

- `TASK-0023`
- `docs/architecture/SYSTEM.md`

## Acceptance Criteria

- [x] protected routes reject missing/invalid credentials without leaking the configured key.
- [x] tenant identity comes only from the authenticated server configuration, never request input.
- [x] knowledge bases list and create through stable backend-neutral contracts.
- [x] create is retry-idempotent by tenant/slug and conflicting names fail explicitly.
- [x] PostgreSQL queries enforce tenant scope.
- [x] default tests use synthetic credentials; disposable integration proves cross-tenant isolation.

## Tests

- Node unit tests, disposable PostgreSQL integration, full lint, typecheck, tests, and builds.

## Status

- Complete. The first protected `/v1` routes use constant-time bearer validation, server-owned tenant identity, strict request schemas, stable safe errors, and PostgreSQL tenant filters. Disposable integration proves idempotency, conflicts, invalid-key rejection, and cross-tenant isolation.
