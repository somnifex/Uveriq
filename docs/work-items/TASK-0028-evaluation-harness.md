# TASK-0028: Evaluation Harness

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Make retrieval quality, citation integrity and coverage, latency, and bounded tool use measurable through a repeatable, secret-free quality gate.

## Scope

- In: versioned evaluation dataset contract, deterministic metrics, per-case and aggregate thresholds, JSON report under `.runtime/test`, unit tests, disposable upload-to-evaluation integration, documented command.
- Out: live-model answer grading, subjective LLM judges, production telemetry dashboards, large benchmark corpora.

## Dependencies

- `TASK-0027`
- `docs/architecture/SYSTEM.md`
- `docs/adr/0005-projection-evidence-provenance.md`
- `docs/adr/0006-pi-agent-runtime-package.md`

## Acceptance Criteria

- [x] datasets are versioned, reviewable, contain no secrets, and declare expected documents/evidence terms and budgets.
- [x] reports measure document recall, citation coverage, citation correctness, latency percentiles, and tool-budget compliance.
- [x] evaluation fails when any declared threshold or provenance invariant fails.
- [x] a disposable integration produces a machine-readable report from the real upload-to-search path.
- [x] default evaluation is deterministic and performs no live-model calls.
- [x] all broader tests and project verification pass with no remaining project Docker resources.

## Tests

- Node metric unit tests, existing Python/Node suites, production builds, and disposable evaluation integration.
- Live-model judging is explicitly excluded.

## Implementation Plan

1. Add dataset and metric/report contracts with focused tests.
2. Measure the real deterministic search path and emit a safe report.
3. Add the project verification entry point and complete project documentation.

## Validation Commands

```text
scripts/pnpm.ps1 test -> metric and existing tests pass
scripts/test-evaluation.ps1 -> report passes and project resources are cleaned
scripts/verify-project.ps1 -> complete default project verification passes
```

## Result

- Implemented: versioned reviewable dataset, deterministic quality metrics and failure thresholds, safe JSON report, real upload-to-search evaluation, and unified project verification command.
- Commands run and outcomes: `scripts/verify-project.ps1 -Integration` passed repository validation, 74 Python tests, 40 Node tests, lint, typecheck, both production builds, repeatable migrations, vector/hybrid retrieval, Knowledge VFS, Apache AGE graph retrieval, and the evaluation gate. Final report measured 1.0 document recall, citation coverage, citation correctness, and tool-budget compliance with 82 ms P50/P95 latency. No `uveriq-dev` containers or volumes remained.
- Remaining issues: no planned roadmap work remains. Live-model behavior remains an explicitly selected optional test surface.
