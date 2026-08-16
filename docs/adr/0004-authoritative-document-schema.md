# ADR-0004: Authoritative Document Schema

Status: accepted
Date: 2026-08-15

## Context

Phase 1 needs exact relational identities for raw source and canonical knowledge before ingestion behavior or derived indexes are implemented. Retried ingestion must identify the same logical document version, while re-parsing must be able to create a new canonical representation without changing the source version.

## Decision

- Use UUID primary keys and UTC database timestamps.
- Scope knowledge-base slugs by `tenant_id`; scope document external keys by knowledge base.
- Identify a document version uniquely by both `(document_id, version_number)` and `(document_id, source_checksum_sha256)`.
- Keep one `SourceFile` per document version. Store its immutable object key, media type, byte size, and checksum.
- Permit multiple `CanonicalDocument` records per document version when parser name, parser version, canonical format, or schema version changes.
- Order `DocumentNode` records uniquely by `(canonical_document_id, ordinal)` and retain structured source location as JSONB.
- Use restrictive authoritative foreign keys. Retention and explicit deletion workflows require a later decision; parent deletion must not silently erase sources or canonical knowledge.

## Consequences

Retries have stable database conflict keys, and changing parsing or chunking does not change the raw source identity. Source and version checksums are both retained and must agree when ingestion writes them; that cross-table invariant belongs to the later transactional ingestion repository.
