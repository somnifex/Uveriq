# TASK-0030: Truthful Runtime Capabilities

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Report only capabilities that are constructed, reachable, correctly scoped, and ready for the selected knowledge base, with safe reasons when unavailable.

## Scope

- In: dynamic tenant/KB capability service, published lexical readiness, bounded backend health, safe reason codes, truthful route inventory, shared contract, UI refresh/rendering, unit and Docker E2E regressions.
- Out: vector/rerank provider adapters, hybrid product wiring, Pi result ownership, VFS/graph production injection, model registry, settings mutation.

## Dependencies

- `TASK-0029`
- `docs/adr/0008-internal-python-runtime-api.md`
- `docs/adr/0009-published-document-index-generations.md`
- `docs/adr/0010-runtime-derived-capability-reporting.md`
- `docs/architecture/SYSTEM.md`
- `docs/architecture/RETRIEVAL.md`

## Acceptance Criteria

- [x] valid provider configuration alone never enables vector, rerank, graph, or Knowledge VFS.
- [x] BM25 is enabled only for an authenticated tenant/KB with a ready published lexical generation and reachable backend.
- [x] capability reads are dynamic and fail closed when the internal runtime or backend is unavailable.
- [x] unavailable capabilities and routes include only closed, safe reason codes.
- [x] advertised agent routes match current product behavior; unsupported AUTO/DEEP are not selectable.
- [x] model identity is informational and never treated as adapter/provider readiness.
- [x] the UI refreshes capability state when the selected KB changes and explains unavailable features without backend details.
- [x] responses contain no credentials, private endpoints, raw exceptions, or caller-controlled tenant scope.

## Tests

- Unit: capability derivation table, no false positives from configuration, safe reasons, tenant/KB forwarding, UI-compatible contract.
- Integration: empty KB, unpublished generation, ready publication, backend unavailable, tenant isolation.
- E2E: selected KB capability display and FAST-only route behavior through the authenticated public API.
- Live-model: not applicable; provider execution remains unverified and no live call is introduced.

## Implementation Plan

1. Add a backward-compatible shared capability status/reason contract.
2. Expose authoritative BM25 publication/backend readiness from the Python runtime.
3. Compose configuration, actual construction, runtime readiness, and Pi wiring in a dynamic control-plane service.
4. Refresh and render scoped capabilities in the UI; fail closed to FAST.
5. Verify unit, build, and real-service paths, then update factual project status.

## Database Impact

No migration. Phase 2 reads `document_publications` and `index_generations` created in migration `0010`.

## Status

- Dynamic internal and public capability reads, shared contract, and scoped UI rendering implemented.
- Full verification passed with 89 Python and 46 Node tests; real Docker upload/publication/capability/tenant-isolation E2E passed.
- Live embedding, rerank, LLM, and vision providers were not invoked and remain unverified.
