# ADR-0007: Evidence-Linked Apache AGE Graph

Status: accepted
Date: 2026-08-15
Supersedes: [ADR-0001](0001-local-infrastructure-images.md) PostgreSQL image decision

## Context

Phase 8 requires relationship retrieval without allowing a graph edge to become factual evidence. The development database is already PostgreSQL 18 and all test state is disposable.

## Decision

- Use the official `apache/age:release_PG18_1.7.0` image as the project PostgreSQL 18 service and enable AGE through a migration.
- Keep extracted `Entity`, `Relationship`, and their Evidence links in relational tables with extractor/model/config identity and retry-stable hashes.
- Treat AGE vertices and edges as a rebuildable projection containing internal UUID identifiers only; canonical names, source content, and credentials are not graph properties.
- Traverse at most two hops with fixed labels and bounded result counts, then resolve returned relationship UUIDs through tenant-scoped relational Evidence links.
- Defer communities, generated graph summaries, and global GraphRAG.

## Consequences

Graph traversal remains replaceable and cannot itself authorize or substantiate a factual citation. Development migrations now require the AGE-enabled PostgreSQL image, while ordinary relational behavior remains PostgreSQL-compatible.
