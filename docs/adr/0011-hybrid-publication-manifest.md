# ADR-0011: Paired Lexical and Vector Publication Manifest

Status: accepted
Date: 2026-08-15

## Context

The document publication pointer introduced in ADR-0009 binds a document version to a single ready lexical generation. Vector generations can be built and marked ready, but they are not published, so FAST retrieval cannot safely merge lexical and vector candidates without risking a vector build that belongs to a different document version.

## Decision

- Extend the single publication manifest so one current pointer binds a `document_version_id` to both a ready `lexical_generation_id` and an optional ready `vector_generation_id`.
- Enforce version membership in the database with a composite foreign key `(document_version_id, vector_generation_id)` referencing `index_generations(document_version_id, id)`, mirroring the existing lexical constraint.
- Keep `vector_generation_id` nullable: a lexical-only publication remains valid until a vector build is explicitly published for that version.
- Record both pointers on every publish or rollback in the append-only history.
- Build lexical and vector generations under the same caller-stable delivery `build_key`. A retry reuses the ready build; a different embedding identity is encoded in the vector backend name and therefore creates a distinct generation.
- Publish lexical and vector together in the delivery completion transaction. A failed vector build leaves the prior publication active.

## Consequences

Backfill leaves existing publications lexical-only, so vector remains unavailable until an explicit vector publication. Searches read published generation IDs from PostgreSQL and require them as a filter for both backends, so ready but unreferenced vector data stays invisible. Vector transport or query failure degrades the affected request to published BM25 without changing the stored publication.
