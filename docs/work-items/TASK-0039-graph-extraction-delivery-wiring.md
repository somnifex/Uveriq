# TASK-0039: Graph Extraction Delivery Wiring

Status: DONE
Owner: unassigned
Updated: 2026-08-15

## Objective

Wire real LLM graph extraction into the delivery pipeline so ingested documents produce evidence-bound graph assertions, closing audit P1-5 and the Phase 7 deferred item.

## Scope

- In: `GraphExtractor` protocol; `LLMGraphExtractor` using `HttpLLMProvider` + `parse_extraction` + a bounded extraction prompt with evidence-scope validation; `DeliveryGraphIndexer` coordinating evidence load → extract → `GraphIndexService`; `PostgresGraphEvidenceLoader`; optional `graph_indexer` wired into `DeliveryCoordinator._execute`; `_graph_indexer_from_env` in `delivery_api.build_runtime`; deterministic unit tests; an offline extractor-driven integration check.
- Out: real LLM behavior (requires opt-in live-provider check), community/global GraphRAG summaries, async worker-ization (ADR-0008), per-document-version graph generation pointer (graph is KB-scoped; readiness is the query-time gate).

## Acceptance Criteria

- [x] A new ingested document with configured LLM credentials produces evidence-bound graph assertions through delivery, without test-seeded assertions.
- [x] Extraction failures are non-fatal: the lexical/vector publication still completes and the document becomes ready; the failed graph generation is recorded.
- [x] Extraction only cites evidence belonging to the document version; out-of-scope evidence is rejected before indexing.
- [x] Delivery with no `graph_indexer` configured is behaviorally unchanged.
- [x] Default tests remain deterministic and offline; no real model was called.

## Result

- Implemented: ADR-0016; `GraphExtractor`/`LLMGraphExtractor`/`ExtractedEvidence`/`GraphExtractionError` in `src/pi_rag/graph_extractor.py`; `DeliveryGraphIndexer`/`PostgresGraphEvidenceLoader`/`GraphEvidenceLoader`/`GraphIndexResult` in `src/pi_rag/delivery_graph.py`; optional `graph_indexer` parameter and `_execute` call in `src/pi_rag/delivery.py`; `_graph_indexer_from_env` + `build_runtime` wiring + imports in `src/pi_rag/delivery_api.py`; `graph_extraction_integration_check.py` added and wired into `infra/test-graph-retrieval.sh`.
- Commands run and outcomes: `uv run --frozen pytest` — 169 passed; `scripts/pnpm.ps1` lint/typecheck/test (70)/build — passed; `scripts/verify-project.ps1` — passed; `scripts/test-graph-retrieval.ps1` — passed (existing graph check + new extraction wiring check both passed against real PostgreSQL + Apache AGE); `scripts/test-document-delivery.ps1` — passed; `scripts/test-live-providers.ps1` — not run.
- Remaining issues: real LLM extraction behavior is not exercised by default suites (requires the opt-in live-provider check with real credentials); graph generation is KB-scoped and not bound to a per-document publication pointer (intentional, since graph entities merge across documents); community/global GraphRAG summaries remain deferred; async worker-ization of extraction remains deferred per ADR-0008.
