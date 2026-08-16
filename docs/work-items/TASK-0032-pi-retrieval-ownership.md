# TASK-0032: Pi Retrieval Ownership for AUTO and DEEP

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Make Pi the retrieval owner for AUTO/DEEP: Pi selects evidence through bounded tool calls, and the deterministic assembler builds the public `results`/`citations`/`source_files` from that selection. FAST remains a no-agent path.

## Context to Load

- `AGENTS.md`
- this work item
- `docs/adr/0012-pi-selection-contract.md`
- `docs/audits/PI_AGENTIC_HYBRID_RAG_IMPLEMENTATION_AUDIT_2026-08-15.md` section P1-2
- `apps/control-plane/src/pi-runtime.ts`, `agent-search.ts`, `app.ts`
- `src/pi_rag/evidence.py`, `delivery_api.py`

## Scope

- In: a unified candidate-reference contract; Pi runtime deriving a deterministic selection from tool calls; an internal `/search/assemble` endpoint; AUTO/DEEP wiring that replaces the FAST response with the assembled selection; safe fallback when no selection is produced.
- Out: Knowledge VFS and graph production wiring, asynchronous workers, live-model execution in default tests.

## Acceptance Criteria

- [x] FAST returns the published hybrid response without running an agent.
- [x] AUTO/DEEP run the bounded Pi runtime and return a response assembled only from candidate references Pi selected.
- [x] Pi free text never enters `results`, `citations`, or `source_files`.
- [x] The selection is deterministic: it derives from `evidence_read` chunk ids intersected with finder candidate references.
- [x] Evidence, citation, and source descriptors stay tenant/KB/document/version-consistent.
- [x] A run with no valid selection degrades to the FAST response with a safe warning.
- [x] Default tests use the faux provider and make no external model calls.

## Tests

- Node runtime/unit tests for selection derivation and FAST-vs-AUTO wiring; Python unit tests for the assemble endpoint; full lint, typecheck, and build.

## Result

- Implemented: ADR-0012; `PiRunResult.selection` derived from `evidence_read` chunk ids intersected with finder candidate references; `PiToolPayload` carries structured `candidates`/`selectedChunkIds`; an internal `/search/assemble` endpoint that runs `EvidenceResponseAssembler` over selected candidate references; AUTO/DEEP wiring that replaces the FAST response with the assembled selection and degrades safely when no selection exists.
- Commands run and outcomes: Python 129 passed; Node 48 passed; lint and typecheck passed.
