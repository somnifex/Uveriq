# System Architecture

## Purpose

Build a Pi-based Agentic Hybrid RAG platform that ingests heterogeneous files and returns traceable search results, evidence citations, and source files.

## Invariants

```text
Raw Source -> Canonical Knowledge -> Derived Projections
```

- `SourceFile`, `CanonicalDocument`, and `Evidence` are authoritative.
- Lexical, vector, graph, metadata, and generated-summary indexes are rebuildable.
- A factual citation must resolve to canonical evidence and the original source version.
- Pi is the primary agent runtime; deterministic storage, ACL, deduplication, and score normalization stay outside the agent.

## Logical Components

1. **Web UI**: knowledge-base management, upload, search, result inspection, citation navigation, and source preview.
2. **Control Plane/API**: stable contracts, authentication/ACL, job control, and provider configuration.
3. **Ingestion Runtime**: source retention, parsing, canonicalization, profiling, projection generation, and indexing.
4. **Retrieval Runtime**: query analysis, fast retrieval, controlled slow retrieval, fusion, reranking, evidence validation, and citation assembly.
5. **Canonical Store**: document versions, canonical nodes, evidence spans, provenance, and processing metadata.
6. **Projection Stores**: BM25, vector, metadata, graph, and optional summaries.
7. **Object Store**: immutable source files and derived renderings.
8. **Knowledge VFS**: read-only logical view over authorized canonical knowledge.

Provider calls are isolated behind `EmbeddingProvider`, `RerankProvider`, `LLMProvider`, and `VisionProvider` adapters.

## Stable Search Contract

```text
query
results[]       # normally document-level
citations[]     # evidence-level
source_files[]  # retrievable source descriptors
meta            # timing, route, warnings, safe trace summary
```

Backend-specific response schemas must not leak into this contract.

## Deployment Boundary

- Python uses the root `uv` environment at `.venv`.
- Node dependencies, if introduced, remain repository-local.
- PostgreSQL, OpenSearch, object storage, and graph services run only through project-owned WSL Docker Compose definitions under `infra/`.
- Logs, caches, fixtures, and temporary test state live under `.runtime/`; development service data is disposable container `tmpfs`.
- No global host environment or unrelated Docker resource may be changed.

## Cross-Cutting Requirements

- Tenant and knowledge-base authorization is enforced before returning candidates or files.
- Ingestion and indexing are versioned, idempotent, retryable, observable, and rebuildable.
- Agent loops have tool, token, time, and iteration budgets.
- Traces expose safe tool metadata, not hidden reasoning or document contents by default.
