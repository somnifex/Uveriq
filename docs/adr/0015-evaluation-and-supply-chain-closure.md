# ADR-0015: Evaluation and Supply-Chain Closure

Status: accepted
Date: 2026-08-15

## Context

Phases 1–9 closed the product mainline and production hardening gaps, but audit P3-1, P2-5, and the audit's step 10 remain open. The current evaluation harness runs one keyword-style golden case against FAST search; it does not prove no-answer behavior, natural-language queries, cross-tenant isolation, or citation/source resolution. The repository also has no project-level `LICENSE` or `NOTICE`, no SBOM or dependency-license gate, and model providers are only named in `.env` — there is no registry recording provider/model/version/license/source/approval, so the actual deployed model weights' licenses and terms are unverified. These gaps block any claim of production-readiness for distribution.

This phase does not call real model services. The live-model gate stays explicitly opt-in; default suites remain deterministic and offline.

## Decision

### Evaluation closure

- Expand the deterministic golden dataset (`tests/fixtures/evaluation/citation-baseline.json` → a versioned dataset directory) to cover: exact-keyword retrieval, natural-language paraphrase, no-answer, cross-tenant isolation, and citation source resolution. The `EvaluationCase` contract gains optional `expected_no_results` and `forbidden_titles` fields for no-answer and isolation cases.
- The dataset runs in the existing offline `document-delivery-integration-check.ts` against the BM25+evidence path; live-model cases remain a separate, explicitly-selected concern and are never part of default verification.
- Reports never store response bodies or private content beyond what the `EvaluationCaseReport` already carries (counts, ratios, latency, tool budget).

### Live-model gate

- `scripts/test-live-providers.ps1` remains opt-in: it no-ops when `.env` is absent or incomplete, never prints credentials, and is excluded from `verify-project.ps1`. A documented invariant test asserts it is not referenced by the default gate.

### Supply-chain closure

- Add a project-level `LICENSE` (Apache-2.0, matching the dominant direct-dependency population) and a `NOTICE` that points to the SBOM and flags packages requiring legal review.
- Add `scripts/generate-sbom.ps1` that enumerates direct Python (`uv tree`/metadata) and Node (`pnpm licenses`) dependencies with their declared license metadata into `.runtime/sbom/` (gitignored). Add `scripts/check-licenses.ps1` as a forbidden-license gate that fails on AGPL/SSPL/BSL/Elastic among direct dependencies and reports LGPL/CC-BY/copolymer packages for legal review without failing.
- License metadata is informational engineering output, not a legal determination.

### Model registry

- Add migration `0013_model_registry` and a `ModelRegistryEntry` domain type recording `provider`, `model`, `revision/version`, `dimensions`, `license`, `source`, and `approval_state` for each configured model provider. The registry is the durable record of which model weights are approved for use and under what license; secrets stay in `.env` and are never persisted in the registry.
- The control plane's capability/settings surface continues to derive from adapter health; the registry is the supply-chain record, not a runtime capability source.

## Consequences

- The golden dataset now covers the failure modes that hid the Phase 1–8 audit gaps; CI runs a deterministic subset, and live-model behavior stays explicitly selected.
- Distribution and legal review have a concrete artifact set: `LICENSE`, `NOTICE`, generated SBOM, a forbidden-license gate, and a model registry. The forbidden list is intentionally narrow (AGPL/SSPL/BSL/Elastic); LGPL/CC-BY packages are surfaced for review, not blocked, because they are already present and blocking them would break the build without resolving the underlying obligation.
- The model registry is additive schema; it does not change runtime retrieval behavior. Populating approval/license for real deployments is an operational step recorded as remaining work.

## Validation

- Deterministic unit tests cover: the expanded `EvaluationCase` no-answer/isolation fields, the license gate (forbidden vs review-only outcomes), and model registry type construction.
- The expanded golden dataset runs through `scripts/test-document-delivery.ps1` (Docker `uveriq-dev`, cleaned up).
- `uv run --frozen pytest`, `scripts/pnpm.ps1` lint/typecheck/test/build, and `scripts/verify-project.ps1` pass; `scripts/test-live-providers.ps1` is not run.
