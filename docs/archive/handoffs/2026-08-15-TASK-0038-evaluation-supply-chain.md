# Phase 10 Handoff — Evaluation and Supply-Chain Closure

Date: 2026-08-15
Work item: `TASK-0038`
Status: done

## Completed

- **Expanded golden dataset** (`TASK-0038`, ADR-0015): `EvaluationCase` now supports `expected_no_results` and `forbidden_titles`; the evaluator handles no-answer and isolation cases. The dataset `tests/fixtures/evaluation/citation-baseline.json` grew from 1 keyword case to 4: exact keyword, natural-language paraphrase, out-of-domain no-answer, and cross-tenant isolation. Files: `apps/control-plane/src/evaluation.ts`, `tests/fixtures/evaluation/citation-baseline.json`, `apps/control-plane/src/document-delivery-integration-check.ts`.
- **Live-model gate isolation**: `scripts/test-live-providers.ps1` stays opt-in (no-ops when `.env` is absent/incomplete). A Node invariant test asserts it is referenced by neither `verify-project.ps1` nor the default `pnpm test` script. Files: `tests/node/workspace-boundaries.test.mjs`.
- **Supply-chain closure** (`TASK-0038`): added project `LICENSE` (Apache-2.0) and `NOTICE`. `scripts/generate-sbom.ps1` emits a SPDX-2.3 SBOM to `.runtime/sbom/sbom.json` (gitignored) from a declared dependency registry. `scripts/check-licenses.ps1` runs the license gate: fails on AGPL/SSPL/BSL/Elastic among direct dependencies and surfaces LGPL/CC-BY packages for legal review without failing. Files: `src/pi_rag/supply_chain.py`, `src/pi_rag/supply_chain_check.py`, `src/pi_rag/_dependencies.py`, `scripts/generate-sbom.ps1`, `scripts/check-licenses.ps1`, `LICENSE`, `NOTICE`.
- **Model registry** (`TASK-0038`): migration `0013_model_registry` and `ModelRegistryEntry`/`ModelRegistryRecord` domain types record provider/model/revision/dimensions/license/source/approval_state without secrets. The registry is the supply-chain record of approved model weights; secrets stay in `.env`. Files: `migrations/versions/0013_model_registry.py`, `src/pi_rag/model_registry.py`.

## Verified

- `uv run --frozen pytest` — 161 passed (was 152; +7 supply-chain, +2 model-registry).
- `scripts/pnpm.ps1` lint, typecheck, test (70), build — passed (was 65 tests; +3 evaluation, +2 supply-chain/live-model invariants).
- `scripts/verify-project.ps1` — full static/unit/build passed.
- `scripts/test-migrations.ps1` — clean upgrade + replay to `0013_model_registry` passed (baseline assertion updated to `0013`).
- `scripts/test-document-delivery.ps1` — passed with the 4-case golden dataset; all cases passed and `evaluation-report.json` records 4 cases.
- `scripts/check-licenses.ps1` — passed (20 accepted, 3 review: `psycopg` LGPL-3.0-only, `sharp` Apache-2.0 AND LGPL-3.0-or-later, `caniuse-lite` CC-BY-4.0).
- `scripts/test-live-providers.ps1` — not run (opt-in, no real credentials).

## Current State

- The golden dataset now covers the failure modes that hid the earlier audit gaps; CI runs the deterministic subset, and live-model cases remain explicitly selected.
- Distribution has a concrete artifact set: `LICENSE`, `NOTICE`, generated SBOM, a forbidden-license gate, and a `model_registry` schema.
- The audit's recommended implementation sequence (steps 1–10) is fully delivered.

## Next Steps

1. Populate `model_registry` with approved production models (provider/model/revision/license/source/approval) and obtain legal sign-off on model weight licenses/terms.
2. Wire a real LLM graph extractor into delivery and version-scope `graph_projection_generations` against the publication manifest (deferred from Phase 7).
3. Real organization identity provider (OIDC/SSO) behind the existing `ApiAuthenticator` boundary; durable audit/trace persistence and OTel/metrics export; move in-memory rate-limit/audit state to a shared store for multi-node production.
4. Browser E2E automation (currently API/E2E only) and a committed per-release SBOM artifact.

## Safety Notes

- Default suites stay deterministic and offline; no real model was called.
- Docker commands remained scoped to `pi-rag-dev`; every integration wrapper cleaned up afterward.
- `.env` stayed ignored and unprinted; the SBOM and license gate never read or emit secrets.
- License metadata is engineering risk identification, not legal advice.
