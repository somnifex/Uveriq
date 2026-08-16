# ADR-0008: Internal Python Runtime API

Status: accepted
Date: 2026-08-15

## Context

The public control plane and Pi runtime are TypeScript, while the implemented source retention, canonicalization, chunk projection, and indexing services are Python. Reimplementing those deterministic services in TypeScript would create two owners for canonical ingestion behavior.

## Decision

- Keep Fastify as the authenticated public API and Python as the owner of ingestion and retrieval execution.
- Connect them through a narrow internal HTTP API with a separate service credential and server-supplied tenant scope.
- Accept raw source bytes internally; multipart parsing remains at the public API boundary.
- Persist all job, canonical, projection, and index state in the existing stores so the internal service is stateless and disposable.
- Use synchronous execution only for the development delivery slice; durable jobs preserve retry and observability semantics for later worker extraction.

## Consequences

Business logic remains single-owned and independently testable. The control plane must not forward caller-supplied tenant identity, and deployments must protect the internal endpoint and credential. Large-file asynchronous scheduling remains a later operational improvement rather than a second ingestion implementation.
