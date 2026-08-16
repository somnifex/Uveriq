# Retrieval Architecture

## Retrieval Model

```text
Finder -> Location -> Reader -> Evidence
```

Finders discover candidates; readers recover canonical content; evidence represents validated source spans. No finder score is itself evidence.

## Routes

### Fast path

Use metadata filtering plus BM25 and vector retrieval. Fuse normalized candidate lists, deduplicate stable document/chunk identities, optionally incorporate graph candidates, rerank within a fixed budget, then read canonical evidence.

### Graph path

Use entities, relationships, and communities for multi-hop or relationship-oriented queries. Graph statements are candidate leads. A statement may appear as a factual result only after resolving to supporting `Evidence`.

### Knowledge VFS slow path

Pi may use read-only, knowledge-base-scoped tools:

```text
kb_list
kb_find
kb_grep
kb_read
kb_inspect
```

Tools expose logical authorized paths, bounded output, and safe metadata. They never provide unrestricted shell or host filesystem access.

## Pi Planning

Pi interprets the query, selects routes, detects evidence gaps, and decides whether another bounded retrieval step is useful. It does not own ACL checks, persistence, score normalization, deterministic fusion, citation validation, or secret handling.

Each run must enforce maximum iterations, tool calls, elapsed time, retrieved bytes/tokens, and provider spend. Budget exhaustion returns the best validated partial result with an explicit warning.

## Result Assembly

1. Apply tenant, knowledge-base, document, and metadata filters.
2. Retrieve candidates from selected finders.
3. Normalize, fuse, and deduplicate deterministically.
4. Rerank only the bounded top set when configured.
5. Read canonical spans and validate provenance.
6. Group document-level results.
7. Emit evidence-level citations and deduplicated source-file descriptors.

Required output fields follow `SYSTEM.md`: `query`, `results`, `citations`, `source_files`, and `meta`.

## Failure Behavior

- A failed optional backend degrades with a warning when another route remains valid.
- Provider errors are classified as retryable or permanent and never leak credentials.
- Results lacking resolvable evidence may be retained only as non-factual diagnostics, never as citations.
- Source access rechecks authorization at read time.

