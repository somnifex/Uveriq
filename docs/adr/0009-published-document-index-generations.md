# ADR-0009: Published Document and Index Generations

Status: accepted
Date: 2026-08-15

## Context

Ready document versions and index generations are currently searchable without an explicit publication boundary. OpenSearch may expose a building or failed generation, document-level aggregation can merge versions, and Evidence assembly does not require the result version.

The fix must preserve canonical knowledge as authority, keep derived indexes rebuildable, and avoid a distributed transaction between PostgreSQL and OpenSearch.

## Decision

- Store the current document publication in PostgreSQL as one tuple of `document_id`, `document_version_id`, and ready lexical `index_generation_id`.
- Record every publish or rollback as an append-only revision while keeping one current pointer per document.
- Treat index generations as immutable build attempts identified by a caller-stable build key. A retry reuses its build; an explicit rebuild uses a new key.
- Write and refresh OpenSearch documents before publication. Searches obtain current published generation IDs from PostgreSQL and require them as an OpenSearch filter, so unreferenced building or failed data is invisible.
- Switch delivery job completion, document readiness, and the publication pointer in one PostgreSQL transaction.
- Key retrieval candidates by both document and document version. Evidence assembly fails closed when canonical Evidence does not match that identity.
- Keep historical SourceFiles authorized and retrievable; publication controls default retrieval visibility, not retention.
- Apply the same publication semantics to vector and graph families in their later wiring milestones. Phase 1 changes vector identity handling but does not claim vector or graph product readiness.

## Consequences

Searches observe either the prior or next committed publication and never a partial build. Rollback is a pointer change rather than index reconstruction. OpenSearch can retain unreferenced derived documents until bounded reconciliation is added. Resolving publication IDs adds one authoritative database read per search; aliasing or snapshot optimization requires measured scale evidence and is deferred.
