# TASK-0020: Canonical Evidence and Citation Assembly

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Resolve retrieval candidates through canonical spans into idempotent Evidence, citations, authorized source descriptors, and the stable search response envelope.

## Scope

- In: chunk-to-canonical reconstruction, evidence identity/content hashes, evidence spans with source locations, per-document evidence budget, citation/source deduplication, safe trace, tenant/knowledge-base checks, real integration from search candidate to source file.
- Out: LLM answer generation, Pi planning, public source download endpoint, frontend rendering, and graph evidence.

## Dependencies

- `TASK-0019`
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/RETRIEVAL.md`
- `docs/architecture/SYSTEM.md`
- `docs/adr/0005-projection-evidence-provenance.md`

## Acceptance Criteria

- [x] evidence text is reconstructed from canonical nodes and must match the selected chunk.
- [x] evidence identity and spans are retry-idempotent.
- [x] citations reference persisted Evidence, not index hits or generated summaries.
- [x] every citation resolves to an authorized original SourceFile descriptor.
- [x] result, citation, and source collections remain distinct in the stable response.
- [x] complete `query -> result -> evidence -> citation -> source file` integration is verified.

## Tests

- unit assembly tests and disposable PostgreSQL/OpenSearch end-to-end evidence integration.

## Status

- Implemented: canonical reconstruction validation, deterministic Evidence/EvidenceSpan identities, tenant-safe materialization, bounded citation assembly, source descriptor deduplication, and safe evidence-read traces.
- Tests: 67 Python and 15 Node tests passed; real query-to-result-to-Evidence-to-Citation-to-SourceFile integration passed idempotency, tenant isolation, wire serialization, and immutable object recovery; lint, typecheck, and production builds passed.
- Remaining issues: the source access path is a contract until the authenticated download endpoint is added; Pi route planning begins next.
