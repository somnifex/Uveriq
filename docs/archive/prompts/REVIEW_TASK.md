# Review Task Prompt

Review the implementation for `{{WORK_ITEM_PATH}}`. Do not modify code unless explicitly requested after the review.

Read `AGENTS.md`, the work item, relevant architecture/ADRs, the diff or changed files, and affected tests. Validate actual behavior rather than restating the design.

Prioritize findings that can cause:

- incorrect results, lost source data, or broken versioning
- citations without canonical evidence/source resolution
- cross-tenant or unauthorized source access
- non-idempotent ingestion/indexing retries
- unbounded Pi loops or unrestricted Knowledge VFS/filesystem access
- secret leakage or global environment pollution
- backend schema leakage through the public API
- migrations that cannot reproduce an empty environment
- missing failure paths or misleading tests

For each finding, give severity, exact file/line, triggering scenario, and smallest safe correction. Avoid style-only findings unless they materially reduce maintainability.

Then list test gaps and architecture/documentation drift. If there are no actionable findings, say so and identify residual risks or unverified suites.

