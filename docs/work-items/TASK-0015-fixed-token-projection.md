# TASK-0015: Fixed-Token Chunk Projection

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Build an idempotent fixed-token fallback projection from canonical nodes while preserving exact ordered node character spans.

## Context to Load

- `AGENTS.md`
- this work item
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/architecture/INGESTION.md`
- `docs/architecture/DATA_MODEL.md`
- `docs/adr/0005-projection-evidence-provenance.md`

## Scope

- In: deterministic whitespace tokenization, bounded window/overlap configuration, multi-node chunks, PostgreSQL projection persistence, configuration identity validation, tenant isolation, retry verification.
- Out: semantic tokenizers, structure/parent-child/table strategies, embeddings, indexing, evidence extraction, and publication.

## Dependencies and Decisions

- Prerequisites: `TASK-0014`; canonical and projection schemas already exist.
- Fixed-token is the required simple fallback; it operates only on canonical nodes.

## Acceptance Criteria

- [x] configured token windows and overlap are deterministic and bounded.
- [x] every chunk has ordered half-open spans into nodes from the same canonical document.
- [x] chunk content is exactly reconstructable from its spans.
- [x] projection identity includes profile, chunker version, and verified configuration hash.
- [x] retries return the same projection without duplicate chunks or spans.
- [x] cross-tenant projection access is rejected.

## Test Requirements

- Required suites: unit and disposable PostgreSQL integration.
- Intentionally excluded: model tokenizers and model calls are not part of this fallback.

## Implementation Plan

1. Implement deterministic planning and transactional projection persistence.
2. Verify multi-node overlap, reconstruction, retry, configuration integrity, and tenant isolation.

## Result

- Implemented: deterministic whitespace-token windows with overlap; exact multi-node half-open spans; canonical configuration hashing; tenant-scoped PostgreSQL loading; transactional, retry-idempotent projection persistence.
- Commands run and outcomes: 51 Python tests passed; `scripts/test-fixed-token-projection.ps1` passed real retain/canonicalize/project/reconstruct/retry/tenant checks and removed scoped services; repository validation, Node lint/typecheck, 14 tests, and production builds passed.
- Remaining issues: structure-aware, parent-child, and table-aware profiles remain; fixed-token intentionally uses a provider-independent whitespace token definition.
