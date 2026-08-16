# TASK-0038: Evaluation and Supply-Chain Closure

Status: DONE
Owner: unassigned
Updated: 2026-08-15

## Objective

Close audit P3-1, P2-5, and the audit's step 10: expand the deterministic evaluation golden dataset, keep the live-model gate explicitly opt-in, and establish supply-chain closure (SBOM, license gate, model registry, project LICENSE/NOTICE).

## Scope

- In: expanded `EvaluationCase` contract (`expected_no_results`, `forbidden_titles`); golden dataset covering exact/natural-language/no-answer/citation-source/isolation; SBOM generation and forbidden-license gate; project `LICENSE`/`NOTICE`; `model_registry` migration + domain types; invariant tests that the live-model gate stays out of default verification.
- Out: real model weight license verification, browser E2E automation, populating the model registry with approved production models, formal legal review (engineering risk identification only).

## Acceptance Criteria

- [x] Golden dataset covers exact keyword, natural-language paraphrase, no-answer, and cross-tenant isolation; runs deterministically in the offline integration check.
- [x] `EvaluationCase` supports `expected_no_results` and `forbidden_titles`; the evaluator handles both.
- [x] `scripts/test-live-providers.ps1` remains opt-in and is provably absent from `verify-project.ps1` and the default `pnpm test` script.
- [x] Repository has a project `LICENSE` (Apache-2.0) and a `NOTICE` pointing to the SBOM and gate.
- [x] `scripts/generate-sbom.ps1` emits a SPDX-2.3 SBOM; `scripts/check-licenses.ps1` fails on AGPL/SSPL/BSL/Elastic and surfaces LGPL/CC-BY for review.
- [x] `model_registry` migration (`0013`) and `ModelRegistryEntry`/`ModelRegistryRecord` types record provider/model/revision/dimensions/license/source/approval without secrets.
- [x] Default tests remain deterministic and offline; no real model was called.

## Result

- Implemented: ADR-0015; expanded `evaluateDataset`/`EvaluationCase` in `apps/control-plane/src/evaluation.ts`; expanded golden dataset `tests/fixtures/evaluation/citation-baseline.json` (4 cases); `document-delivery-integration-check.ts` runs all four cases; `src/pi_rag/model_registry.py` + migration `0013_model_registry`; `src/pi_rag/supply_chain.py` + `src/pi_rag/supply_chain_check.py` + `src/pi_rag/_dependencies.py`; `scripts/generate-sbom.ps1` + `scripts/check-licenses.ps1`; `LICENSE` + `NOTICE`; live-model-gate and supply-chain invariant tests in `tests/node/workspace-boundaries.test.mjs`.
- Commands run and outcomes: `uv run --frozen pytest` — 161 passed; `scripts/pnpm.ps1` lint/typecheck/test (70)/build — passed; `scripts/verify-project.ps1` — passed; `scripts/test-migrations.ps1` — clean upgrade + replay to `0013_model_registry` passed; `scripts/test-document-delivery.ps1` — passed with the 4-case golden dataset (all cases passed); `scripts/check-licenses.ps1` — passed (20 accepted, 3 review: psycopg/sharp/caniuse-lite); `scripts/test-live-providers.ps1` — not run (opt-in, no credentials).
- Remaining issues: model weight license/approval for real deployments must be populated in `model_registry` and legally reviewed; SBOM is regenerated per release (no committed SBOM artifact); browser E2E automation is still absent; the live-model gate is structurally opt-in but has not been exercised with real credentials.
