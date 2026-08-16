# TASK-0026: Search Delivery API

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Expose the implemented retrieval, evidence, citation, chunk-preview, and bounded Pi capabilities through stable authenticated APIs.

## Scope

- In: FAST BM25 search assembly, canonical evidence and citations, source descriptors, chunk preview, safe search traces, AUTO/DEEP Pi execution adapter, provider capability/settings read model, tenant-scoped public routes, disposable end-to-end tests.
- Out: settings mutation, live-model calls in default tests, community GraphRAG, browser UI.

## Dependencies

- `TASK-0025`
- `docs/architecture/SYSTEM.md`
- `docs/adr/0005-projection-evidence-provenance.md`
- `docs/adr/0006-pi-agent-runtime-package.md`
- `docs/adr/0007-evidence-linked-age-graph.md`
- `docs/adr/0008-internal-python-runtime-api.md`

## Acceptance Criteria

- [x] FAST search returns document-level results, evidence-level citations, source descriptors, and safe trace metadata through the stable contract.
- [x] every citation resolves through canonical evidence to an authorized original source file.
- [x] chunk previews retain hierarchy and canonical span provenance without exposing storage paths.
- [x] AUTO/DEEP requests execute only through the bounded Pi runtime and degrade safely when model configuration is unavailable.
- [x] model/settings output reports capabilities without serializing credentials.
- [x] all routes reject invalid credentials and enforce server-owned tenant and requested knowledge-base scope.

## Tests

- Python and Node unit tests plus disposable upload-to-search/citation/source integration.
- Live-model tests are explicit and excluded from default validation.

## Implementation Plan

1. Add the Python search assembly and internal read endpoints.
2. Add public search, preview, and settings routes with Pi route selection.
3. Verify the complete query-to-source path and bounded failure behavior.

## Validation Commands

```text
uv run pytest -> all Python unit tests pass
scripts/pnpm.ps1 test -> all Node tests pass
scripts/test-search-delivery.ps1 -> disposable query-to-source path passes and cleans up
```

## Result

- Implemented: authenticated stable search, canonical evidence/citation assembly, source descriptors, chunk preview, bounded configured Pi adapter with safe fallback, and credential-free capability settings.
- Commands run and outcomes: Python suite 74 passed; Node suite 38 passed; lint and typecheck passed; `scripts/test-search-delivery.ps1` passed upload-to-search/citation/source/preview, retry identity, cross-tenant isolation, and cleanup checks.
- Remaining issues: browser UI and Phase 10 evaluation remain.
