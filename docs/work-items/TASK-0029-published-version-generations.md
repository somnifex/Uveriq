# TASK-0029: Published Document Versions and Index Generations

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Make the default search path serve one explicitly published version and lexical index generation per document, with version-consistent Evidence, Citation, and SourceFile output.

## Scope

- In: immutable lexical build generations, transactional document publication, rollback, published-generation BM25 filtering, version-aware aggregation, fail-closed Evidence validation, concurrent version allocation, migration/backfill, unit and Docker E2E regressions.
- Out: public rollback API/UI, real vector providers, graph publication wiring, Pi/VFS product wiring, capability reporting, source viewer, and performance redesign for very large publication sets.

## Dependencies

- `docs/audits/PI_AGENTIC_HYBRID_RAG_IMPLEMENTATION_AUDIT_2026-08-15.md`
- `docs/adr/0004-authoritative-document-schema.md`
- `docs/adr/0005-projection-evidence-provenance.md`
- `docs/adr/0009-published-document-index-generations.md`
- `docs/architecture/RETRIEVAL.md`

## Acceptance Criteria

- [x] one document has at most one current published document version and lexical generation.
- [x] a generation remains invisible while building and after failure.
- [x] publishing or rolling back switches the document version and lexical generation in one database transaction.
- [x] the previous publication continues serving until a replacement is committed.
- [x] BM25 always filters by the authoritative published generation set.
- [x] aggregation never merges chunks from different document versions.
- [x] Evidence assembly rejects document-version mismatches and citations resolve to a source from the result version.
- [x] concurrent identical uploads converge and concurrent distinct uploads allocate distinct versions without leaking uniqueness errors.
- [x] tenant and knowledge-base isolation remains intact.

## Tests

- Unit: publication-aware query contract, version-aware aggregation, Evidence mismatch failure, generation build idempotency.
- Integration: migration/backfill, build/failed/publish/rollback lifecycle, concurrent version allocation, tenant/KB isolation.
- E2E: upload v1/v2; old-only term disappears after publish; shared terms cannot mix result, citation, or source versions.
- Live-model: not applicable; no provider call is introduced.

## Implementation Plan

1. Add publication tables and immutable generation build keys with a deterministic backfill.
2. Make delivery return the ready lexical generation and publish it transactionally with job/version completion.
3. Resolve published generations before BM25 and require them in the backend query.
4. key candidates by document and version, then enforce the same invariant during Evidence assembly.
5. add lifecycle, concurrency, and end-to-end regression tests.

## Failure and Rollback

- Backend build failure records a safe generation error and leaves the current publication unchanged.
- Publication is a PostgreSQL pointer switch; rollback republishes a prior ready version/generation and records an append-only history event.
- Orphaned unreferenced OpenSearch generation documents remain derived data and are safe to reconcile later.

## Status

- Migration, publication transaction, published-generation filtering, version-safe evidence, rollback, and concurrency control implemented.
- Unit, migration, real-service publication, source-retention concurrency, search-delivery, BM25, vector, and evidence checks passed.
