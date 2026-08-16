# ADR-0012: Pi Selection Contract for AUTO and DEEP Retrieval

Status: accepted
Date: 2026-08-15

## Context

AUTO and DEEP requests run Pi, but Pi's free-text answer and its tool findings never enter the public `results`/`citations`/`source_files` response. Pi is a bystander that observes the FAST response. Deterministic evidence assembly already lives in Python's `EvidenceResponseAssembler`, which is the authoritative reader/validator.

## Decision

- Keep FAST a no-agent path. For AUTO and DEEP, Pi's job is to produce a constrained evidence selection, not a free-text answer.
- Model every finder tool (`hybrid_search`, `deep_search`, `graph_search`) as returning candidate references with `document_id`, `document_version_id`, `chunk_ids`, `title`, `score`, and `snippet`. Knowledge VFS discovery resolves to the same candidate-reference shape before it can be selected.
- The Pi runtime derives the selection deterministically from Pi's tool calls: the selected set is the discovered candidates whose `chunk_ids` Pi passed to `evidence_read`. Pi's free text never enters the public contract.
- Add an internal `/search/assemble` endpoint on the Python runtime that accepts candidate references and returns the full `SearchResponse` through `EvidenceResponseAssembler.assemble`, so deterministic grouping, evidence validation, citation, and source-file assembly remain single-owned.
- Budgets from ADR-0006 continue to bound every AUTO/DEEP run; exhausted budgets return the best validated partial selection with a warning.

## Consequences

Pi becomes the retrieval owner for AUTO/DEEP while deterministic storage, deduplication, score normalization, evidence validation, and citation assembly stay in Python. The public response is always assembled deterministically, so a model's prose can never become a citation. FAST is unchanged. The selection contract is also the unified ref contract required before Knowledge VFS and graph discoveries can enter the response.
