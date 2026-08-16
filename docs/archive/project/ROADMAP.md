# Roadmap

Phases are outcome gates, not dates. Each implementation session should normally complete one scoped work item.

## Phase 0 — Repository Foundation

Governance, repository baseline, Python `uv`, TypeScript/pnpm workspace, validated configuration, project-owned Docker services, migration baseline, and local health verification.

Exit: the repository installs reproducibly and PostgreSQL, OpenSearch, and S3-compatible storage become healthy through `infra/docker-compose.dev.yml` without changing global machine state.

Work items: `TASK-0001` through `TASK-0007`.

## Phase 1 — Core Domain Contracts

Define `Document`, `DocumentVersion`, `CanonicalDocument`, `DocumentNode`, `ChunkProjection`, `Chunk`, `Evidence`, `Citation`, `SourceFile`, stable search contracts, and provider interfaces.

## Phase 2 — Canonical Ingestion

Implement upload, source retention, Docling parsing, canonical representation, document versioning, and retryable jobs.

## Phase 3 — Adaptive Chunking

Implement versioned ingestion profiles, document analysis, structure-aware chunking, fixed-token fallback, parent-child projection, and preview tooling.

## Phase 4 — Fast Retrieval

Implement OpenSearch BM25/vector indexing, hybrid fusion, metadata filters, embeddings, and bounded reranking.

## Phase 5 — Evidence and Citation

Verify the complete `query -> result -> evidence -> citation -> source file` path.

## Phase 6 — Pi Agent Runtime

Integrate Pi for query routing and bounded FAST/AUTO/DEEP planning with safe execution traces.

## Phase 7 — Knowledge VFS

Expose scoped, read-only `kb_list`, `kb_find`, `kb_grep`, `kb_read`, and `kb_inspect` tools.

## Phase 8 — Graph Retrieval

Build evidence-linked entities and relationships, graph search, and Apache AGE integration. Defer community/global GraphRAG until justified.

## Phase 9 — User Interface

Build knowledge-base, document, ingestion, chunk preview, search, citation, source viewer, job, model, and settings experiences.

## Phase 10 — Evaluation

Measure retrieval quality, citation correctness/coverage, latency, and bounded agent tool use with repeatable datasets.
