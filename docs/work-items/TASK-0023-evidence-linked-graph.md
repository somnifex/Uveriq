# TASK-0023: Evidence-Linked Graph Retrieval

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Build a bounded Apache AGE graph projection whose relationship candidates always resolve to tenant-scoped canonical Evidence.

## Scope

- In: entity/relationship/evidence-link contracts, reproducible migration, idempotent assertion persistence, AGE projection, one/two-hop graph search, evidence resolution, Pi graph tool, unit and disposable integration tests.
- Out: unrestricted Cypher, LLM extraction calls, community detection, graph summaries, global GraphRAG, graph-native authorization, factual citations directly from edges.

## Dependencies

- `TASK-0020`
- `TASK-0021`
- `docs/architecture/DATA_MODEL.md`
- `docs/architecture/RETRIEVAL.md`
- `docs/adr/0007-evidence-linked-age-graph.md`

## Acceptance Criteria

- [x] Entity and Relationship remain distinct and record extractor/model/config versions.
- [x] entities and relationships are retry-idempotent and every accepted relationship links to real Evidence in the same knowledge base.
- [x] AGE stores only internal projection identifiers and is rebuildable from relational graph records.
- [x] graph traversal is tenant/knowledge-base scoped, fixed to at most two hops, and result bounded.
- [x] graph candidates without resolvable Evidence cannot be returned as factual candidates.
- [x] Pi exposes bounded `graph_search` outside FAST without accepting tenant scope from the model.
- [x] disposable integration verifies AGE traversal, Evidence resolution, retry behavior, and cross-scope denial.

## Tests

- Python unit tests, Pi runtime tests, migration/infrastructure checks, disposable AGE integration, full lint, typecheck, tests, and builds.

## Status

- Complete. Relational graph assertions retain extraction identity and canonical Evidence links, while the AGE projection stores only internal IDs. Real PG18 AGE tests prove idempotent projection, one/two-hop retrieval, evidence resolution, scope denial, clean rebuilds, and project-resource cleanup.
