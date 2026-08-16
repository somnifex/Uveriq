# TASK-0033: Knowledge VFS Production Injection and Budgets

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Objective

Wire the bounded Knowledge VFS tools into the production Pi AUTO/DEEP assembly, make VFS discoveries selectable through the candidate-reference contract from TASK-0032, and add a cumulative result-byte budget.

## Context to Load

- `AGENTS.md`
- this work item
- `docs/adr/0012-pi-selection-contract.md`
- `docs/audits/PI_AGENTIC_HYBRID_RAG_IMPLEMENTATION_AUDIT_2026-08-15.md` section P1-3
- `apps/control-plane/src/knowledge-vfs.ts`, `knowledge-vfs-pi.ts`, `knowledge-vfs-postgres.ts`, `pi-runtime.ts`, `agent-search.ts`

## Scope

- In: node-to-chunk resolution so VFS read/grep results carry `chunk_ids`; VFS Pi tools return candidate references; production injection of VFS tools into AUTO/DEEP; a cumulative result-byte budget on the Pi runtime.
- Out: graph production wiring, real model execution in default tests, host filesystem access.

## Acceptance Criteria

- [x] VFS `read` and `grep` results carry `chunk_ids` plus document/version identity, resolving through `chunk_spans` to ready chunks only.
- [x] VFS Pi tools surface candidate references, and Pi can select them via `evidence_read` so they enter the public response.
- [x] VFS tools are injected into AUTO/DEEP only when configured, and never accept scope from the model.
- [x] The Pi runtime enforces a cumulative result-byte budget in addition to per-call, tool-call, turn, and wall-time budgets.
- [x] Default tests remain offline and use the faux provider.

## Tests

- Node unit tests for node-to-chunk mapping, VFS candidate references, cumulative budget enforcement, and production injection. Python unit tests where relevant. Full lint, typecheck, tests, and build.

## Result

- Implemented: `resolveChunkIds` node-to-chunk resolution in `knowledge-vfs-postgres.ts`; `chunk_ids`/document/version identity on VFS read and grep results; VFS Pi tools returning candidate references; production injection of VFS tools into the AUTO/DEEP Pi runtime; cumulative result-byte budget in `pi-runtime.ts`.
- Commands run and outcomes: Node 49 passed; Python 143 passed; lint and typecheck passed; `scripts/test-knowledge-vfs.ps1` passed.
