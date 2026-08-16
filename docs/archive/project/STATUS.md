# Project Status

Updated: 2026-08-15

## Current Phase

Audit remediation — Phases 1–10 complete, plus the Phase 7 deferred graph-extraction delivery wiring (TASK-0039). The audit's recommended sequence (steps 1–10) is fully delivered; remaining work is operational (real model weight licensing, real identity provider, durable telemetry) rather than mainline feature gaps.

## Working

- repository-local Python and Node toolchains with locked dependencies
- passing Python and Node unit suites, lint, type checking, and production builds
- project-scoped disposable PostgreSQL, OpenSearch, and S3-compatible development services
- authoritative documents, versions, source files, canonical documents, nodes, projections, chunks, evidence, citations, and source descriptors
- retry-safe source retention and concurrent document-version allocation
- deterministic text and local Docling canonicalization paths
- fixed-token, structure-aware, and parent-child chunk projections
- immutable lexical and vector build attempts sharing one caller-stable delivery build key
- paired lexical/vector publication manifest (one pointer per document version) with append-only history and rollback
- transactional atomic lexical/vector publish on delivery completion; failed vector builds leave the prior publication active
- BM25 and vector queries restricted to ready, currently published generations for their document versions
- deterministic RRF fusion plus optional bounded, validated rerank over the fused prefix
- FAST hybrid retrieval with safe degradation to published BM25 when vector/rerank deps fail at query time
- Pi AUTO/DEEP result ownership: Pi selects evidence through bounded tools and the deterministic assembler builds the public response from that selection
- Knowledge VFS tools injected into AUTO/DEEP with node-to-chunk resolution and a cumulative result-byte budget
- evidence-bound graph extraction contract (entities, relationships, mentions, aliases) with strict parsing, LLM adapter, and alias-aware seed matching
- real LLM graph extraction wired into delivery: ingested documents produce evidence-bound graph assertions through `DeliveryGraphIndexer` when an LLM provider is configured; extraction failures are non-fatal to the lexical/vector publication
- profile-routing boundary replacing the hardcoded delivery profile
- citation locator quality (page/bbox/line/section/unavailable) carried from canonical provenance through evidence into the citation contract and UI
- document-version-aware aggregation and fail-closed Evidence version validation
- dynamic tenant/knowledge-base capability reporting derived from adapter construction, published lexical/vector readiness, and bounded index health
- safe unavailable reason codes; graph, Knowledge VFS, AUTO, and DEEP remain unadvertised as connected product capabilities
- capability-aware UI that refreshes per selected knowledge base and exposes only currently supported search routes
- authenticated knowledge-base, document delivery, search, preview, and source-download HTTP paths
- swappable identity boundary resolving subject/tenant/roles with a centralized role gate on all KB/document/source/tool queries; static bearer retained as the dev fallback
- structured redacting logger with request_id/agent_run_id correlation threaded into logs, internal calls, and response meta
- minimal safe audit events for authentication, KB creation, document upload, and source download
- per-principal token-bucket rate limiting on mutating and search routes
- batched evidence materialization (one context query and one spans query for N chunks) preserving the canonical-span integrity and retry-idempotency invariants
- expanded deterministic golden dataset (exact keyword, natural-language paraphrase, no-answer, cross-tenant isolation) with `expected_no_results` and `forbidden_titles` evaluator support
- live-model gate that remains explicitly opt-in and is provably excluded from default verification
- project `LICENSE` (Apache-2.0) and `NOTICE`; SBOM generation and a forbidden-license gate (AGPL/SSPL/BSL/Elastic) with LGPL/CC-BY surfaced for review
- model registry schema (`0013`) and domain types recording provider/model/revision/dimensions/license/source/approval without secrets
- deterministic Pi, Knowledge VFS, graph, vector/hybrid, evaluation, supply-chain, and UI components covered at their current unit/integration boundaries

## In Progress

- none; Phase 10 has reached its verified boundary

## Next

- Populate the `model_registry` with approved production models and obtain legal sign-off on model weight licenses/terms (operational, not a mainline gap)
- Exercise real LLM graph extraction through the opt-in live-provider check (the wiring is verified offline with a deterministic fake LLM)
- Wire a real organization identity provider (OIDC/SSO) behind the existing `ApiAuthenticator` boundary and add durable audit/trace persistence plus OTel export (P2-2 persistence scope)
- Run the opt-in live-provider smoke check (`scripts/test-live-providers.ps1`) only when real model credentials are intentionally supplied

## Important Risks

- the default product search path is FAST hybrid; live provider behavior has not been exercised and must remain explicitly selected
- graph extraction is wired into delivery but has only been exercised offline with a deterministic fake LLM; real LLM behavior is unverified until the opt-in live check runs
- configured model credentials do not yet prove adapter reachability until the opt-in live check is run
- identity/RBAC, rate-limit, and audit state are in-memory and per-process; a real identity provider, shared rate-limit store, and durable audit backend are required for multi-node production
- the SBOM is regenerated per release from a declared dependency registry; formal legal review of LGPL/CC-BY packages (`psycopg`, `sharp`, `caniuse-lite`) and model service terms is required before distribution
- development service data is disposable and is not a production persistence design
- Docker commands must remain scoped to `uveriq-dev`, and `.env` must remain ignored and unprinted
