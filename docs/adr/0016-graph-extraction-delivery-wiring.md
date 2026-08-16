# ADR-0016: Graph Extraction Delivery Wiring

Status: accepted
Date: 2026-08-15

## Context

Phase 7 delivered the evidence-bound graph extraction contract (`graph_extraction.parse_extraction`), an `HttpLLMProvider`, and `entity_mentions`/`entity_aliases` storage, but real extraction is not wired into delivery: a newly uploaded document produces no graph assertions, and `graph_projection_generations` is never advanced by the product pipeline (audit P1-5, §6.4). The graph storage, traversal, and seed matching work, but only against assertions seeded by tests. This means GraphRAG is unreachable for real ingested documents and cannot be advertised as a connected product capability.

The graph model is knowledge-base-scoped (entities merge across documents), while the lexical/vector publication manifest is per-document-version. Graph query already restricts to `graph_projection_generations.status = 'ready'`, so "version-scoping" in the sense the audit intends is already enforced at query time: only ready graph generations are read. The missing piece is producing and publishing those generations from real ingested evidence.

## Decision

- Introduce a `GraphExtractor` protocol that produces an `ExtractionDraft` from a document version's evidence: `extract(tenant_id, knowledge_base_id, canonical_document_id, evidence) -> ExtractionDraft`. The extractor reads canonical evidence text (never raw object-store bytes or credentials) and returns draft entity/relationship/mention/alias assertions bound to real evidence ids.
- Implement `LLMGraphExtractor` using `HttpLLMProvider` + a bounded extraction prompt, then `parse_extraction`. The real LLM call requires live-model credentials and stays explicitly opt-in; the delivery wiring does not call any model when no graph indexer is configured.
- Introduce a `DeliveryGraphIndexer` protocol and a default implementation that coordinates: load the document version's evidence, run the extractor, and call `GraphIndexService.index` with a `GraphProcessorIdentity` derived from the configured LLM. Failures are isolated: a graph extraction failure does not roll back the lexical/vector publication (graph is a rebuildable derived index, per AGENTS.md §6), and is recorded as a failed graph generation rather than a failed document delivery.
- Wire an optional `graph_indexer` into `DeliveryCoordinator._execute`, run after the lexical (and optional vector) index succeeds and before the repository `complete`. When no `graph_indexer` is configured, delivery behavior is unchanged. The graph generation id is not added to the per-document publication pointer because graph is KB-scoped; readiness remains the query-time gate.
- Extraction only runs against evidence that the document version actually produced. Mentions and aliases are passed through; the `GraphIndexService` already enforces entity-key uniqueness and evidence linkage.

## Consequences

- Real documents now produce evidence-bound graph assertions when an LLM provider is configured, closing the largest remaining "isolated capability island." Graph search becomes reachable for ingested content without test-seeded assertions.
- Graph extraction failures are non-fatal to the document delivery: the document still becomes ready and searchable via BM25/vector. A failed graph generation is visible in `graph_projection_generations.status = 'failed'` and can be rebuilt.
- The real LLM behavior is not exercised by default suites; it requires the opt-in live-provider check. Default verification uses a deterministic fake LLM transport so the wiring is proven without network or credentials.
- This does not change the synchronous delivery model (async worker-ization stays deferred per ADR-0008) and does not introduce a community/global GraphRAG summary path (still deferred).

## Validation

- Deterministic unit tests: a fake LLM transport returning a fixed extraction JSON drives `LLMGraphExtractor`; a fake `DeliveryGraphIndexer` records that delivery invokes it after projection; delivery with no graph indexer is unchanged.
- The graph integration check exercises the extractor-driven path offline with a deterministic fake LLM response.
- `uv run --frozen pytest`, `scripts/pnpm.ps1` lint/typecheck/test/build, `scripts/verify-project.ps1`, `scripts/test-graph-retrieval.ps1`, and `scripts/test-document-delivery.ps1` pass; `scripts/test-live-providers.ps1` is not run.
