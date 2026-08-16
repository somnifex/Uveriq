# Data Model

## Authoritative Entities

| Entity | Responsibility |
|---|---|
| `KnowledgeBase` | Tenant-scoped collection, policy, and retrieval boundary. |
| `Document` | Stable logical document identity. |
| `DocumentVersion` | Immutable version created from a source checksum. |
| `SourceFile` | Original object, media type, size, checksum, and storage locator. |
| `CanonicalDocument` | Versioned format-neutral representation of a document version. |
| `DocumentNode` | Ordered structural unit with text/content and source location. |
| `Evidence` | Canonical span suitable for factual support. |

## Derived Entities

| Entity | Responsibility |
|---|---|
| `IngestionProfile` | Versioned parser, chunking, enrichment, and indexing policy. |
| `ChunkProjection` | A reproducible chunking run over one canonical document. |
| `Chunk` | Retrieval unit linked to canonical node/span ranges. |
| `EmbeddingRecord` | Model/version-specific vector for a projection unit. |
| `Entity` | Extracted graph node with provenance. |
| `Relationship` | Extracted graph edge with supporting evidence references. |
| `IndexGeneration` | Backend projection version and publication state. |

## Response Entities

| Entity | Responsibility |
|---|---|
| `SearchResult` | Ranked, normally document-level result with score explanation. |
| `Citation` | Response-local reference to one or more validated evidence spans. |
| `SourceFileDescriptor` | Authorized file identity and retrieval/preview metadata. |

## Required Relationships

```text
KnowledgeBase 1--* Document
Document 1--* DocumentVersion
DocumentVersion 1--1 SourceFile
DocumentVersion 1--* CanonicalDocument
CanonicalDocument 1--* DocumentNode
CanonicalDocument 1--* ChunkProjection
ChunkProjection 1--* Chunk
Evidence *--1 CanonicalDocument
Evidence *--* DocumentNode
Citation *--* Evidence
Relationship *--* Evidence
```

## Invariants

- `Document != DocumentVersion != CanonicalDocument`.
- `Chunk != Evidence != Citation`.
- Derived records include their algorithm/model/config version.
- Stable IDs and uniqueness constraints make retries idempotent.
- Canonical and evidence location fields remain sufficient to recover source context.
- Deleting or superseding an index never deletes authoritative source/canonical data.
- Graph confidence never substitutes for evidence provenance.

Exact columns, database types, retention, and deletion policies require an ADR and an implementation work item before schema creation.

