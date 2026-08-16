# TASK-0027: User Interface

Status: DONE  
Owner: unassigned  
Updated: 2026-08-15

## Goal

Deliver a responsive, accessible, non-technical browser experience for the completed knowledge and retrieval APIs.

## Scope

- In: control-plane startup entry point, secure same-origin web proxy, workspace-key session, knowledge-base create/select, document upload/status, FAST/AUTO/DEEP search, citation/source navigation, chunk preview, job and capability displays, responsive states and browser tests.
- Out: SSO/user directory, persistent browser credentials, settings mutation, collaborative editing, live-model tests.

## Dependencies

- `TASK-0026`
- `docs/architecture/SYSTEM.md`
- `docs/adr/0008-internal-python-runtime-api.md`

## Acceptance Criteria

- [x] a user can enter a workspace key, create/select a knowledge base, and upload a supported file without technical configuration screens.
- [x] document delivery and job state are understandable and refreshable.
- [x] search route selection presents results, quotes, sources, and safe retrieval activity without exposing hidden reasoning.
- [x] source download and canonical chunk preview are reachable from the relevant result/document.
- [x] capability settings show configured model identities but never keys.
- [x] layouts work on mobile and desktop with keyboard focus, labels, semantic elements, and reduced-motion support.
- [x] production builds and browser-facing integration tests pass without real model calls.

## Tests

- Node unit/contract tests, Next production build, and browser-facing deterministic integration.
- Live-model tests are excluded.

## Implementation Plan

1. Add executable API server and same-origin web proxy.
2. Build the single-workspace application shell and complete user flows.
3. Verify responsive/accessibility behavior and real API integration.

## Validation Commands

```text
scripts/pnpm.ps1 lint -> passes
scripts/pnpm.ps1 typecheck -> passes
scripts/pnpm.ps1 test -> passes
scripts/pnpm.ps1 build -> passes
```

## Result

- Implemented: executable control-plane server, same-origin browser proxy, session-only workspace key, responsive knowledge-base/upload/search/citation/source/job/preview/settings workspace, explicit focus states, and reduced-motion behavior.
- Commands run and outcomes: pnpm lint/typecheck/test/build passed (38 Node tests); production Next and control-plane builds succeeded; local browser inspection found no console errors, no horizontal overflow at 390 px, and correct semantic labels on the access screen.
- Remaining issues: Phase 10 evaluation harness remains.
