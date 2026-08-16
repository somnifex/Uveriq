# TASK-0035: Evidence-Bound Graph Extraction Scaffolding

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Add the deterministic scaffolding for real knowledge extraction: an extraction contract with mentions and aliases, a strict parser, an LLM provider adapter, and persistent mention/alias storage with alias-aware seed matching.

## Scope

- In: `EntityMention`/`EntityAlias` domain types; a strict `parse_extraction` JSON parser producing assertions plus mentions/aliases; `HttpLLMProvider`; migration `0012` with `entity_mentions` and `entity_aliases`; graph persistence and alias-aware seed matching.
- Out: delivery-time graph generation wiring, resolution/merge UI, community/global GraphRAG, live-model extraction in default tests.

## Acceptance Criteria

- [x] Extraction output is parsed strictly into entities, relationships, mentions, and aliases; malformed or cross-key output is rejected.
- [x] Mentions and aliases persist idempotently and retain their evidence provenance.
- [x] Graph seed matching finds entities by canonical name or alias.
- [x] The LLM provider adapter maps transport and response failures to safe typed errors.
- [x] Default tests remain offline and use no real model calls.

## Result

- Implemented: `EntityMention`/`EntityAlias` in `src/pi_rag/graph.py`; `parse_extraction` in `src/pi_rag/graph_extraction.py`; `HttpLLMProvider` in `src/pi_rag/providers/http.py`; migration `0012_entity_mentions_aliases`; mention/alias persistence and alias-aware seed matching in `src/pi_rag/graph_postgres.py`.
- Commands run and outcomes: Python 143 passed; Node 49 passed; lint and typecheck passed; `scripts/test-migrations.ps1` and `scripts/test-graph-retrieval.ps1` passed.
- Remaining issues: real extraction requires wiring an LLM extractor into delivery and version-scoping `graph_projection_generations` against the publication manifest; resolution/merge is still absent. These remain explicitly deferred.
