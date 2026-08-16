# TASK-0003: TypeScript Workspace Baseline

Status: DONE  
Owner: Codex  
Updated: 2026-08-15

## Objective

Create a repository-local pnpm workspace for the Fastify control plane, Next.js UI, and shared TypeScript contracts.

## Scope

- In: root package manifest, pnpm lockfile/workspace, strict TypeScript settings, lint/typecheck/test smoke commands.
- Out: public APIs, UI features, Pi integration, and provider implementations.

## Non-Goals

- No application feature or backend service integration.

## Dependencies

- `TASK-0001`; confirmed repository-local Node/pnpm runtime.

## Relevant Documents

- `AGENTS.md`
- `docs/architecture/SYSTEM.md`
- `docs/engineering/LOCAL_ENV.md`

## Acceptance Criteria

- [x] pnpm install is reproducible from the lockfile.
- [x] typecheck and deterministic tests pass.
- [x] frontend cannot import server-only configuration modules.

## Tests

- Typecheck and workspace unit smoke tests.

## Result

- Implemented: added a repository-local portable Node bootstrap and pnpm wrapper, a locked pnpm workspace for Fastify, Next.js, and shared contracts, strict TypeScript and ESLint configuration, and an enforced frontend/server boundary.
- Commands run and outcomes: frozen offline install passed; lint and boundary checks passed; workspace typecheck passed; 3 deterministic tests passed; Fastify and Next.js production builds passed; repository baseline validation passed.
- Remaining issues: validated runtime configuration and secret handling belong to `TASK-0004`.
