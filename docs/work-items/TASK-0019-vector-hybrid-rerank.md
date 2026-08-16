# TASK-0019: Vector Projection, Hybrid Fusion, and Rerank

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Complete Phase 4 with model-versioned embedding records, rebuildable OpenSearch vector search, deterministic lexical/vector fusion, and bounded optional reranking.

## Scope

- In: embedding cache schema, explicit provider/model/version/dimensions, batch embedding and validation, vector index generation, tenant-filtered k-NN, reciprocal-rank fusion, fixed rerank budget, deterministic fakes and disposable integration.
- Out: live-model tests, evidence/citation assembly, query-agent planning, and public HTTP API.

## Dependencies

- `TASK-0018`
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/RETRIEVAL.md`
- `docs/architecture/SYSTEM.md`
- provider contracts from `TASK-0010`

## Acceptance Criteria

- [x] embedding identity includes provider, model, version, dimensions, and chunk content hash.
- [x] retry reuses cached vectors and one deterministic vector index generation.
- [x] vector search enforces tenant and knowledge-base filters.
- [x] hybrid fusion is deterministic, deduplicated, and independent of backend score scales.
- [x] reranking is optional, validates provider output, and never exceeds its candidate budget.
- [x] default tests make no external model calls.

## Tests

- unit tests with deterministic providers and HTTP transport; disposable PostgreSQL/OpenSearch integration.

## Status

- Implemented: migration `0008_embedding_records`, explicit embedding identities, retry cache integrity, OpenSearch k-NN generations, tenant/knowledge-base vector filters, RRF, and validated bounded reranking.
- Tests: 65 Python and 15 Node tests passed; deterministic real PostgreSQL/OpenSearch integration passed cached indexing, k-NN, filters, hybrid fusion, reranking, and ready generations; migrations, lint, typecheck, and production builds passed without live model calls.
- Remaining issues: provider HTTP adapters and live-model qualification remain delivery configuration work; Phase 5 must resolve candidates to canonical evidence before public factual responses.
