# TASK-0036: Citation Source Locator

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Give every citation an honest raw-source locator so readers can jump to the supporting location when the format supports it, without weakening canonical quote validation.

## Scope

- In: a `CitationLocator` contract (`quality`/`page`/`bbox`/`line_start`/`line_end`/`section`); derivation from `document_nodes.source_location`; propagation through `MaterializedEvidence` into `Citation`; TS contract and UI rendering; explicit `unavailable` quality.
- Out: PDF/DOCX page/bbox rendering, server-side range/preview endpoints, browser annotation.

## Acceptance Criteria

- [x] Every citation carries a `locator` with a `quality` of `page`, `line`, `section`, or `unavailable`.
- [x] `page`/`bbox` come from PDF/Docling provenance and `line_start`/`line_end` from text/markdown provenance.
- [x] Locator values never include object-store keys or credentials.
- [x] The UI renders page, line, section, or an explicit "unable to locate precisely" fallback.
- [x] Default tests remain deterministic and offline.

## Result

- Implemented: ADR-0013; `CitationLocator` and `locator_from_location` in `src/pi_rag/domain/search.py`; `MaterializedEvidence.locator` in `src/pi_rag/evidence.py`; locator propagation in `src/pi_rag/evidence_postgres.py`; TS `CitationLocator`/`Citation.locator` in `packages/contracts/src/index.ts`; UI `locatorLabel` in `apps/web/app/page.tsx`.
- Commands run and outcomes: Python 150 passed; Node 49 passed; lint, typecheck, and `scripts/test-document-delivery.ps1` passed.
- Remaining issues: page/bbox rendering and a server-side source preview/range endpoint remain deferred (requires a rendering adapter per format).
