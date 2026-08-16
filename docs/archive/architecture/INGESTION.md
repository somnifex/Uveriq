# Ingestion Architecture

## Pipeline

```text
upload
-> retain source file
-> create document version
-> detect and parse
-> canonicalize
-> choose ingestion profile
-> build chunk projections
-> embed/index/extract graph
-> validate and publish
```

Every stage records input identity, processor/model version, status, attempts, timings, and safe error details. Retrying a stage must not duplicate versions, chunks, embeddings, graph assertions, or jobs.

## Source and Canonical Layers

- Retain every accepted raw file and its checksum.
- A new byte sequence creates a new `DocumentVersion`; repeated identical input is deduplicated according to the active work item's policy.
- Parsing produces a format-neutral `CanonicalDocument` composed of ordered `DocumentNode` objects.
- Preserve provenance such as page, slide, sheet, section path, offsets, bounding boxes, and parser version when available.
- Re-chunking operates on canonical data and must not require source parsing again.

Initial format targets are PDF, DOCX, PPTX, Markdown, HTML, and TXT. A work item must define the formats it actually implements.

## Ingestion Profiles

An `IngestionProfile` selects parser options, chunking strategy, size/overlap budgets, enrichment, embedding, graph extraction, and validation rules. Selection may use MIME type, document structure, language, size, tables/code density, explicit user choice, and provider capability.

Supported architecture targets:

- `fixed-token`
- `structure-aware`
- `parent-child`
- `table-aware`
- `semantic`
- `faq-aware`
- `clause-aware`
- `code-aware`

Only implement profiles required by the current milestone. Store the chosen profile and version so projections are reproducible.

## Chunk Projections

Chunks are derived retrieval units, not facts. Each chunk must point to canonical node ranges and retain enough location data to reconstruct evidence. Changing a chunker creates a new projection version and leaves canonical content unchanged.

## Publication Rules

A document version becomes searchable only after required projections succeed and referential checks pass. Partial failures remain observable and retryable; they must not silently replace the last healthy searchable version.

## Validation

Verify at least:

- checksum and source retention
- canonical node ordering and non-empty content
- projection-to-canonical references
- deterministic retry behavior
- index counts and version tags
- evidence reconstruction to the source location

