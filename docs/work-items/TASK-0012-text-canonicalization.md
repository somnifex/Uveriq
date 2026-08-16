# TASK-0012: Text and Markdown Canonicalization

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Read an authorized retained TXT or Markdown source and idempotently persist a versioned canonical document with ordered, source-located nodes.

## Context to Load

- `AGENTS.md`
- this work item
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/INGESTION.md`
- `docs/architecture/DATA_MODEL.md`
- `docs/adr/0004-authoritative-document-schema.md`

## Scope

- In: immutable object reads with checksum verification, parser protocol/registry, UTF-8 TXT parser, Markdown heading/paragraph/code parser, tenant-authorized source lookup, idempotent canonical persistence, unit and real-service integration tests.
- Out: PDF/DOCX/PPTX/HTML adapters, OCR/vision, chunking, jobs, HTTP upload, and indexing.

## Non-Goals

- Parsing never changes `DocumentVersion` or `SourceFile` identity.
- No parser result is treated as a retrieval chunk or evidence.

## Dependencies and Decisions

- Prerequisites: `TASK-0011`.
- Existing decisions: parsing and chunking are separate; parser/schema versions identify canonical representations.
- New decision required: none for deterministic built-in text formats.

## Implementation Notes

Decode UTF-8 strictly, normalize line endings, preserve one-based line locations, and reject empty or malformed content. Reusing the same parser identity must return the existing canonical document only when every stored node matches the deterministic parse output.

## Acceptance Criteria

- [x] TXT and Markdown produce ordered, nonempty canonical nodes with line provenance.
- [x] identical canonicalization retries create no duplicate document or nodes.
- [x] object bytes are verified against retained SHA-256 before parsing.
- [x] unsupported media, invalid UTF-8, empty content, and cross-tenant access fail with typed safe errors.
- [x] unit tests are offline and integration uses only disposable project PostgreSQL/SeaweedFS.

## Test Requirements

- Required suites: unit, integration.
- Intentionally excluded suites and reason: Docling, live-model, retrieval, and UI e2e are later work.

## Implementation Plan

1. Add object read and deterministic parser/canonicalization boundaries.
2. Persist and verify canonical retries against real project services.

## Validation Commands

```text
uv run pytest -> parser, checksum, authorization, and retry behavior pass offline
scripts/test-canonicalization.ps1 -> retained source resolves to one canonical document and stable nodes
```

## Documentation Impact

- Architecture: none.
- ADR: none.
- User/operations: add opt-in canonicalization integration command.

## Risks and Rollback

- Risk: Markdown parsing is intentionally structural but minimal and is not CommonMark rendering.
- Safe rollback or disable path: parser selection is by media type; canonical data remains versioned and may be regenerated with a later parser version.

## Result

- Implemented: checksum-validating immutable reads, parser registry, deterministic TXT/Markdown parsers, tenant-scoped source lookup, idempotent canonical persistence, and real-service integration harness.
- Commands run and outcomes: `uv run pytest` passed 35 tests; `scripts/test-canonicalization.ps1` passed real retain/read/parse/persist/retry/tenant checks; full non-Docker regression, Node tests, typecheck, and both builds passed.
- Remaining issues: Docling-backed PDF/DOCX/PPTX/HTML support, retryable jobs, chunking, and publication remain.
