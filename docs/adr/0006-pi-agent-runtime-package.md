# ADR-0006: Pi Agent Runtime Package

Status: accepted
Date: 2026-08-15

## Context

The retrieval planner requires the real Pi agent runtime. The original `@mariozechner/pi-agent-core` namespace is deprecated in favor of the actively maintained official package.

## Decision

- Use repository-local `@earendil-works/pi-agent-core` and matching `@earendil-works/pi-ai` versions.
- Use Pi's low-level, sessionless `agentLoop` so persistence, ACL, deterministic fusion, and evidence validation remain platform-owned.
- Inject only scoped retrieval tools and enforce external time, turn, tool-call, and result-size budgets.
- Use Pi's faux provider for default tests; live model tests remain explicitly selected.

## Consequences

Pi is the primary retrieval agent runtime without taking ownership of canonical storage or authorization. Runtime upgrades require contract tests because the official package evolves independently.
