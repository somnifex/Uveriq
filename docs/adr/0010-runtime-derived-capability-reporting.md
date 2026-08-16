# ADR-0010: Runtime-Derived Capability Reporting

Status: accepted  
Date: 2026-08-15

## Context

The settings API inferred availability from environment configuration and reported isolated or unconstructed vector, rerank, graph, and Knowledge VFS modules as enabled. Configuration proves neither provider health nor tenant/knowledge-base index readiness.

## Decision

- Derive public capabilities dynamically from actual runtime construction, bounded dependency readiness, current published index state, and production Pi tool wiring.
- Keep tenant identity server-owned and accept an optional knowledge-base scope for readiness that depends on published data.
- Preserve the existing retrieval booleans for compatibility, but require a closed safe reason code for every unavailable capability or route.
- Treat model names as informational configuration only; never infer adapter or provider readiness from them.
- Fail closed when a readiness source is unavailable and never return provider endpoints, credentials, or raw errors.

## Consequences

The UI can hide unsupported routes and explain unavailable features without exposing infrastructure details. Capability reads perform bounded runtime checks and are intentionally dynamic rather than a startup snapshot. Advanced capabilities remain false until their adapters, publication semantics, health checks, and product wiring are implemented and verified.
