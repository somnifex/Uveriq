# TASK-0021: Bounded Pi Retrieval Runtime

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Run FAST/AUTO/DEEP retrieval planning through the official Pi agent loop with scoped tools and hard external budgets.

## Scope

- In: official Pi dependencies, sessionless agent loop, route policies, scoped hybrid/evidence/deep tools, turn/tool/time/result-byte budgets, safe traces, faux-provider tests.
- Out: unrestricted filesystem/shell tools, persistence, direct ACL decisions, deterministic fusion/evidence writes, live-model execution, Knowledge VFS tool implementations.

## Dependencies

- `TASK-0020`
- `docs/architecture/RETRIEVAL.md`
- `docs/architecture/SYSTEM.md`
- `docs/adr/0006-pi-agent-runtime-package.md`

## Acceptance Criteria

- [x] the official Pi agent loop executes retrieval tools and produces a final response.
- [x] tenant and knowledge-base scope cannot be supplied or changed by model tool arguments.
- [x] FAST/AUTO/DEEP policies have explicit turn, tool, elapsed-time, and result-byte budgets.
- [x] budget exhaustion stops or blocks further work independently of model self-reporting.
- [x] traces contain tool/status/duration/count only, never hidden reasoning or document bodies.
- [x] default tests use Pi's faux provider and no real credentials.

## Tests

- Node unit/runtime tests plus full lint, typecheck, and builds.

## Status

- Complete. Pi's sessionless loop is scoped by closure-owned tenant and knowledge-base identity; deterministic tests cover normal retrieval, tool and turn termination, oversized results, hard elapsed-time cancellation, safe traces, and DEEP tool exposure.
