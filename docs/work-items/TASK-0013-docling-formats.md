# TASK-0013: Docling Structured Format Adapter

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Canonicalize retained PDF, DOCX, PPTX, and HTML sources through Docling without enabling remote services, OCR, VLM, or vision calls.

## Context to Load

- `AGENTS.md`
- this work item
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/INGESTION.md`
- `docs/adr/0004-authoritative-document-schema.md`

## Scope

- In: locked MIT-licensed modular Docling dependency, in-memory format-specific parsers, text/table extraction, Docling item/page/char/bbox provenance, offline unit fakes, disposable real-format integration fixtures.
- Out: scanned-image OCR, picture descriptions, VLM, remote services, legacy Office through LibreOffice, XLSX, and model downloads.

## Non-Goals

- Do not infer or guess a vision API.
- Pictures without textual content are not converted into factual text.

## Dependencies and Decisions

- Prerequisites: `TASK-0012`.
- Existing decisions: parser adapters produce canonical nodes and are independent of chunking.
- Dependency: `docling-slim` with only conversion core and PDF/DOCX/PPTX/HTML format extras; Docling code is MIT-licensed.

## Implementation Notes

Use one parser instance per media type so in-memory streams retain a safe extension. The modular package's `DocumentConverter` imports the optional model stack unconditionally in 2.120.1, so call the version-pinned local declarative backends directly; use the PyPdfium backend for embedded PDF text. Cap file size and convert only nonempty text/table items. Store safe structural provenance and no raw conversion errors.

## Acceptance Criteria

- [x] PDF, DOCX, PPTX, and HTML fixtures each produce nonempty canonical nodes.
- [x] nodes retain Docling item reference and available page/char/bbox provenance.
- [x] parser identity includes the locked Docling version and remains retry-idempotent.
- [x] conversion is in-memory and never enables remote services, OCR, VLM, or vision providers.
- [x] malformed inputs fail with a stable safe error.

## Test Requirements

- Required suites: unit, integration.
- Intentionally excluded suites and reason: scanned-document live OCR and model calls are explicitly out of scope.

## Implementation Plan

1. Add minimal Docling extras and a lazy, format-restricted parser adapter.
2. Verify four synthetic formats and idempotent persistence on project services.

## Validation Commands

```text
uv run pytest -> adapter mapping and safe failures pass without external calls
scripts/test-docling-formats.ps1 -> four real formats canonicalize on disposable services
```

## Documentation Impact

- Architecture: none.
- ADR: none.
- User/operations: document supported/unsupported format modes.

## Risks and Rollback

- Risk: PDF text-only mode does not cover scanned pages.
- Safe rollback or disable path: remove format parsers from the registry; source files remain retained and can be reparsed later.

## Result

- Implemented: locked modular Docling format dependencies; local PDF, DOCX, PPTX, and HTML adapters; safe conversion limits and failures; structural/page/character/bbox provenance; disposable four-format integration fixtures.
- Commands run and outcomes: `uv run pytest -q` (39 passed); `scripts/test-docling-formats.ps1` (four formats and retry persistence passed, scoped services removed); `scripts/verify-phase0.ps1` (repository validation, Python/Node tests, lint, typecheck, and builds passed).
- Remaining issues: scanned or image-only sources require a future explicitly configured OCR/VLM path and currently fail when no textual nodes are available.
