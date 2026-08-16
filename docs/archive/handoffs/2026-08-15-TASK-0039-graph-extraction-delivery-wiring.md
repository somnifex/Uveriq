# Graph Extraction Delivery Wiring Handoff

Date: 2026-08-15
Work item: `TASK-0039`
Status: done

## Completed

- **Graph extractor** (`TASK-0039`, ADR-0016): `GraphExtractor` protocol + `LLMGraphExtractor` using `HttpLLMProvider` + `parse_extraction` + a bounded extraction prompt that cites only the document version's evidence. Extraction validates that all cited evidence belongs to the document version before indexing. Files: `src/uveriq/graph_extractor.py`.
- **Delivery wiring** (`TASK-0039`): `DeliveryGraphIndexer` coordinates evidence load → extract → `GraphIndexService.index`; `PostgresGraphEvidenceLoader` reads a document version's evidence with tenant/KB authorization. An optional `graph_indexer` is wired into `DeliveryCoordinator._execute`, run after lexical/vector indexing succeeds and before the repository `complete`. Extraction failures are non-fatal: the lexical/vector publication still completes and the document becomes ready; the failed graph generation is recorded. `_graph_indexer_from_env` constructs the indexer from `LLM_*` env vars in `build_runtime`. Files: `src/uveriq/delivery_graph.py`, `src/uveriq/delivery.py`, `src/uveriq/delivery_api.py`.

## Design notes

- Graph entities merge across documents, so `graph_projection_generations` is knowledge-base-scoped (not per-document-version). Graph query already restricts to `status = 'ready'`, which is the version-scoping gate: only ready graph generations are read. The gap closed here is producing and publishing those generations from real ingested evidence.
- Graph is a rebuildable derived index (AGENTS.md §6); a graph failure never rolls back the canonical lexical/vector publication already prepared.

## Verified

- `uv run --frozen pytest` — 169 passed (was 161; +5 extractor, +3 delivery-wiring).
- `scripts/pnpm.ps1` lint, typecheck, test (70), build — passed.
- `scripts/verify-project.ps1` — passed.
- `scripts/test-graph-retrieval.ps1` — passed: existing evidence-linked Apache AGE graph check + new `graph_extraction_integration_check` (extractor → indexer → AGE projection against real PostgreSQL + Apache AGE, deterministic fake LLM) both passed.
- `scripts/test-document-delivery.ps1` — passed (delivery path with no LLM configured is unchanged).
- `scripts/test-live-providers.ps1` — not run (opt-in, no real credentials).

## Current State

- Real ingested documents now produce evidence-bound graph assertions when an LLM provider is configured, through the product delivery pipeline — the largest "isolated capability island" is now connected.
- The audit's recommended implementation sequence (steps 1–10) plus the Phase 7 deferred graph-extraction wiring are all delivered.

## Next Steps

1. Exercise real LLM graph extraction through the opt-in live-provider check (the wiring is proven offline with a deterministic fake LLM).
2. Populate `model_registry` with approved production models and obtain legal sign-off on model weight licenses/terms.
3. Real organization identity provider (OIDC/SSO) behind the existing `ApiAuthenticator` boundary; durable audit/trace persistence and OTel/metrics export; move in-memory rate-limit/audit state to a shared store for multi-node production.
4. Community/global GraphRAG summaries (still deferred); async worker-ization of extraction (ADR-0008).

## Safety Notes

- Default suites stay deterministic and offline; no real model was called.
- Docker commands remained scoped to `uveriq-dev`; every integration wrapper cleaned up afterward.
- `.env` stayed ignored and unprinted; the extractor only reads canonical evidence text, never raw object-store bytes or credentials.
