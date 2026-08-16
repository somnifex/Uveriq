# TASK-0018: Versioned OpenSearch BM25 Projection

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Index ready leaf/child chunks into a rebuildable, tenant-filtered OpenSearch BM25 projection and return backend-neutral document candidates.

## Scope

- In: index-generation metadata, deterministic OpenSearch document IDs/mapping, bulk retry idempotency, tenant/knowledge-base filters, lexical candidates, document-level aggregation, safe failures, disposable PostgreSQL/OpenSearch integration.
- Out: embeddings, hybrid fusion, reranking, evidence/citations, public HTTP search API, and long-lived index persistence.

## Dependencies

- `TASK-0017`
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/RETRIEVAL.md`
- `docs/architecture/SYSTEM.md`
- `docs/architecture/DATA_MODEL.md`

## Acceptance Criteria

- [x] only ready leaf/child chunks are indexed with canonical and tenant identities.
- [x] retries reuse one generation and deterministic OpenSearch document IDs.
- [x] searches enforce tenant and knowledge-base filters.
- [x] backend hits are aggregated to stable document-level candidates.
- [x] failed indexing is observable without storing raw secret-bearing errors.
- [x] PostgreSQL and OpenSearch test state remains disposable.

## Tests

- unit HTTP/fusion-free aggregation tests and disposable PostgreSQL/OpenSearch integration.

## Status

- Implemented: migration `0007_index_generations`, tenant-authorized ready-chunk loading, stable generation and OpenSearch document identities, strict mapping, idempotent bulk indexing, filtered BM25, safe index failure state, and document-level aggregation.
- Tests: 61 Python and 15 Node tests passed; real PostgreSQL/OpenSearch integration passed index retry, generation count, query aggregation, and tenant/knowledge-base filtering; migration integration, lint, typecheck, and production builds passed.
- Remaining issues: vector projection, hybrid fusion, metadata filters beyond tenancy/knowledge base, and reranking remain in Phase 4.
