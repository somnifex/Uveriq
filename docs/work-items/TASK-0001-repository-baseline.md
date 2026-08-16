# TASK-0001: Repository Safety Baseline

Status: DONE  
Owner: Codex  
Updated: 2026-08-15

## Objective

Create a versioned, secret-safe repository root with a minimal documented layout and a deterministic baseline validation command.

## Context to Load

- `AGENTS.md`
- this work item
- `docs/prompts/IMPLEMENT_TASK.md`
- `docs/engineering/LOCAL_ENV.md`

## Scope

- In: initialize Git; preserve `.env`; verify ignore rules; add root project overview; add a dependency-free repository validation script.
- Out: Python/Node manifests, package installation, application code, Docker services, databases, model calls, and RAG behavior.

## Non-Goals

- Do not implement any later Phase 0 work item or Phase 1 domain contract.

## Dependencies and Decisions

- Prerequisites: governance documentation baseline.
- Existing ADRs: none.
- New decision required: none; language and infrastructure choices remain in later tasks.

## Acceptance Criteria

- [x] Git metadata exists only for this repository.
- [x] `.env`, `.venv/`, `.runtime/`, Node outputs, and Python outputs are ignored.
- [x] `.env.example` contains provider variable names and no populated credentials.
- [x] the repository overview identifies component boundaries without claiming unimplemented behavior.
- [x] one dependency-free command validates the baseline and fails clearly on violations.

## Test Requirements

- Required suites: baseline structural validation only.
- Excluded: unit, integration, live-model, and e2e because no application runtime exists.

## Implementation Plan

1. Add the root overview and baseline validator.
2. Initialize Git without staging or committing files.
3. Run the validator and inspect repository status.

## Validation Commands

```text
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/validate-repository.ps1
git status --short --branch
```

## Result

- Implemented: initialized an empty `main` Git repository; added the root overview and dependency-free safety validator.
- Commands run and outcomes: repository validator passed; Git ignore checks passed for `.env`, `.venv/`, `.runtime/`, and `node_modules/`; repository status contains no ignored secret/runtime content.
- Remaining issues: runtime manifests and toolchain repair belong to `TASK-0002` and `TASK-0003`.
