# TASK-0031: Real Hybrid Retrieval

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Make the production FAST path index and search published lexical and vector generations for the same document version, combine them with deterministic RRF, optionally apply bounded reranking, and preserve the existing Evidence → Citation → SourceFile closure.

## Context to Load

- `AGENTS.md`
- this work item
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/SYSTEM.md`
- `docs/architecture/RETRIEVAL.md`
- `docs/adr/0008-internal-python-runtime-api.md`
- `docs/adr/0009-published-document-index-generations.md`
- `docs/adr/0010-runtime-derived-capability-reporting.md`
- `docs/audits/PI_AGENTIC_HYBRID_RAG_IMPLEMENTATION_AUDIT_2026-08-15.md` sections P1-1 and 15

## Scope

- In: concrete provider-neutral HTTP embedding and rerank adapters; model identity/dimension configuration; version-scoped vector builds; atomic lexical/vector publication; FAST hybrid search with RRF and optional bounded reranking; truthful capability readiness; deterministic unit, Docker integration, E2E, and explicitly selected live-provider checks.
- Out: Pi AUTO/DEEP result ownership, Knowledge VFS or graph product wiring, asynchronous worker decomposition, UI redesign, model registry UI, broad profile routing, graph generation publication.

## Non-Goals

- Do not introduce LangChain, LangGraph, LlamaIndex, Haystack, or another primary agent framework.
- Do not call a real provider from default unit, integration, E2E, lint, typecheck, or build commands.
- Do not publish a lexical-only replacement as the new current document version once hybrid publication is enabled.
- Do not expose provider endpoints, keys, response bodies, vector values, or raw provider errors through public APIs or traces.

## Dependencies and Decisions

- Prerequisites: `TASK-0029` and `TASK-0030` are complete; migration head is `0010_document_publications`.
- Existing modules to reuse: `providers/contracts.py`, `vector_retrieval.py`, `vector_postgres.py`, `OpenSearchVectorBackend`, `HybridSearchService`, canonical Evidence assembly.
- New ADR required before code: define one publication manifest that binds a document version to both ready lexical and ready vector generations; migration must enforce that each referenced generation belongs to the published version.
- Provider decision: implement the existing `EmbeddingProvider`/`RerankProvider` interfaces with concentrated HTTP adapters. Embedding uses an OpenAI-compatible `/embeddings` request. Reranking uses one documented JSON `/rerank` request/response contract. Do not scatter provider HTTP calls through delivery or search services.
- Configuration decision: add explicit non-secret model identity inputs, including embedding dimensions and model version. Never infer dimensions from an unbounded production request or silently accept a provider model change.
- Failure decision: a failed new vector build leaves the prior publication active. A temporary vector/rerank query failure degrades the request to published BM25 only with a safe warning; malformed provider output is rejected and never used for ranking.

## Implementation Notes

1. Start with a read-only call-site audit. Confirm the current production construction in `src/uveriq/delivery_api.py`, delivery completion in `src/uveriq/delivery.py` and `src/uveriq/delivery_postgres.py`, and current vector identity/retry behavior in `src/uveriq/vector_postgres.py`.
2. Add a migration after `0010` for the vector side of the publication manifest. It must preserve the Phase 1 invariant: a current pointer references generations for exactly its `document_version_id`; rollback selects prior ready lexical/vector pairs. Backfill must keep existing lexical publication valid and leave vector unavailable until a vector build is explicitly published.
3. Add concrete adapters under `src/uveriq/providers/`. Map transport, authorization, rate-limit, invalid-request, malformed-response, and provider-unavailable outcomes to existing typed `ProviderError` kinds with safe messages. Batch embeddings with explicit item and byte ceilings.
4. Refactor the synchronous delivery composition only enough to build lexical and vector generations under one stable job build key and complete/publish them atomically. Reuse cached `embedding_records` by content hash plus full model identity. A retry must reuse the same ready build rather than rewrite it.
5. Update vector backend search to require current published vector generation IDs, tenant, KB, and document version identity. It must not surface ready but unreferenced vector data.
6. Construct the FAST finder from published BM25 plus published vector search. Use current `HybridSearchService` RRF behavior, retain composite document/version identities, and send only the bounded fused prefix to a configured reranker. Preserve deterministic order for ties.
7. Keep Evidence assembly unchanged as the authoritative reader/validator. Search traces may contain safe `bm25_search`, `vector_search`, `rrf_fusion`, `rerank`, and fallback status/count/duration summaries only.
8. Update `RuntimeCapabilityService` inputs so vector/rerank become true only when their adapter is constructed and healthy, the selected KB has a published ready vector generation, and FAST actually uses the hybrid finder. BM25 remains usable when optional vector/rerank dependencies fail at query time.

## Acceptance Criteria

- [x] A production upload creates lexical and vector derived generations for the same document version using a stable delivery build identity.
- [x] A current publication binds both ready generations to the same document version; a failed or building vector generation is invisible.
- [x] Retry reuses matching cached embeddings and ready generations; a different model identity creates a distinct rebuild.
- [x] FAST candidate retrieval filters lexical and vector results to the current published generations and never merges document versions.
- [x] RRF combines published lexical/vector candidates deterministically; reranking is optional, bounded, and validates all returned IDs and scores.
- [x] Vector or rerank transport failure produces a safe BM25-only fallback warning; invalid provider output is not silently accepted.
- [x] Evidence, citation, and source descriptors remain tenant/KB/document/version-consistent after hybrid retrieval.
- [x] Capability reporting turns vector/rerank on only when the selected KB's publication, adapters, and dependencies are ready.
- [x] Default tests make no external provider calls; the opt-in live-provider suite is separately named and reads `.env` without printing secrets.

## Test Requirements

- Unit: adapter request/response validation and safe error mapping; vector cache/retry; build-key idempotency; vector generation filtering; RRF/reranker edge cases; fallback warnings; capability truth table.
- Integration: real PostgreSQL/OpenSearch/object storage plus a project-managed deterministic provider stub; empty/unpublished/failed/rollback vector publication; tenant and KB isolation.
- E2E: upload → canonical → projection → lexical + embedding → vector generation → atomic publication → FAST hybrid → Evidence → Citation → SourceFile; v1/v2 replacement must never combine versions.
- Live-model: explicit `scripts/test-live-providers.ps1` only. It must use a tiny non-sensitive fixture, bounded request count, redacted logs, and never run from default verification.

## Implementation Plan

1. Audit production call sites and write the hybrid publication ADR.
2. Add the vector publication migration and persistence/query contracts.
3. Implement HTTP provider adapters and deterministic adapter tests.
4. Build lexical/vector generations together and publish their manifest atomically.
5. Wire FAST hybrid/RRF/rerank with safe degradation and capabilities.
6. Add Docker provider-stub integration, public E2E, then selected live-provider validation.

## Validation Commands

```text
uv run --frozen pytest tests/unit/test_vector_hybrid.py tests/unit/providers -q -> pass without network
scripts/pnpm.ps1 test -> pass
scripts/test-migrations.ps1 -> clean migration/replay pass
scripts/test-vector-hybrid.ps1 -> deterministic Docker vector/RRF pass
scripts/test-publication.ps1 -> lexical/vector publication and rollback pass
scripts/test-document-delivery.ps1 -> public upload-to-hybrid-evidence-source E2E pass
scripts/verify-project.ps1 -> full static/unit/build pass
scripts/test-live-providers.ps1 -> explicitly selected only; report verified or not verified
```

## Documentation Impact

- Architecture: update `docs/architecture/RETRIEVAL.md` only if the published hybrid manifest changes the documented retrieval contract.
- ADR: add one short hybrid publication manifest ADR before migration work.
- User/operations: document new non-secret environment variable names in `.env.example`; update capability semantics and live-provider invocation instructions.

## Risks and Rollback

- Risk: a vector build can be ready but unrelated to the published document version. Mitigation: database-enforced paired publication manifest and generation filters on every vector query.
- Risk: provider API dialect/dimensions differ from configuration. Mitigation: adapter contract tests, explicit identity/dimensions, typed error mapping, and an opt-in live smoke check.
- Risk: a hybrid dependency outage reduces availability. Mitigation: preserve the already published lexical generation and degrade only the affected request to BM25 with a safe warning.
- Risk: migration leaves existing lexical publications unusable. Mitigation: backfill lexical-only pointers, represent vector as unavailable, and verify clean upgrade plus replay before enabling hybrid construction.
- Safe rollback: disable vector/rerank construction through configuration, retain current lexical publication, and continue published BM25 search. Do not delete derived OpenSearch data during rollback.

## Result

- Implemented: concrete HTTP embedding/rerank adapters; paired lexical/vector publication manifest (ADR-0011, migration 0011); version-scoped vector builds under the delivery build key; atomic lexical/vector publication; published-generation-filtered vector search; FAST hybrid BM25+vector+RRF with optional bounded rerank and safe BM25 fallback; truthful vector/rerank capability reporting; opt-in live-provider smoke script.
- Commands run and outcomes:
  - `uv run --frozen pytest` — 125 passed (offline).
  - `scripts/pnpm.ps1` lint, typecheck, test (46), build — passed.
  - `scripts/test-migrations.ps1` — clean upgrade and replay to `0011_hybrid_publication_manifest` passed.
  - `scripts/test-vector-hybrid.ps1` — deterministic Docker vector/RRF/rerank + published vector generation passed.
  - `scripts/test-publication.ps1` — lexical publication plus new `hybrid_publication_integration_check` (atomic lexical/vector publish, v1/v2 replacement, rollback) passed.
  - `scripts/test-document-delivery.ps1` — public upload-to-evidence-source E2E passed (default deterministic path stays offline).
  - `scripts/verify-project.ps1` — full static/unit/build passed.
  - `scripts/test-live-providers.ps1` — not run; opt-in only.
- Remaining issues: live-provider smoke test is not exercised (no real model calls made). Pi AUTO/DEEP result ownership, Knowledge VFS/graph product wiring, and asynchronous worker decomposition remain out of scope for this task.
