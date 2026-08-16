# ADR-0005: Projection and Evidence Provenance

Status: accepted
Date: 2026-08-15

## Context

Chunks are rebuildable retrieval units, while evidence is the canonical support used by factual citations. Both can span multiple canonical nodes, and later chunking strategies must remain reproducible without reparsing a source.

## Decision

- Version `IngestionProfile` by knowledge base, name, and positive version number; store its strategy, JSON configuration, and SHA-256 configuration hash.
- Identify `ChunkProjection` by canonical document, profile, chunker name/version, and configuration hash.
- Keep `Chunk` content and token counts separate from ordered `ChunkSpan` references to canonical nodes.
- Keep `Evidence` quote text, content hash, and a span-aware idempotency hash separate from ordered `EvidenceSpan` references to canonical nodes and source-location metadata.
- Use zero-based, half-open character ranges where `end_char > start_char`.
- Allow projection-owned chunks and chunk spans to cascade when a derived projection is removed. Evidence foreign keys remain restrictive so canonical support cannot disappear silently.

## Consequences

Rechunking creates a new projection identity, multi-node spans remain reconstructable, and a retrieval candidate cannot be mistaken for factual evidence. Application writers must additionally verify that all nodes in one chunk or evidence record belong to its declared canonical document; this cross-table invariant will be enforced transactionally by later repositories.
