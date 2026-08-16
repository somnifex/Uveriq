# Debug Task Prompt

Diagnose the failure described in `{{WORK_ITEM_PATH_OR_INCIDENT}}`.

Read `AGENTS.md`, the incident/work item, only relevant architecture/ADRs, and the failing path. Reproduce safely before changing code when practical.

Use this loop:

1. Record the observed behavior, expected behavior, and smallest reproduction.
2. Classify the boundary: input, canonicalization, projection/index, provider, retrieval, evidence/citation, authorization, infrastructure, or UI/API.
3. Gather bounded evidence from project logs/tests without printing secrets or full private document content.
4. Form competing hypotheses and run the cheapest discriminating check.
5. Identify the root cause; do not patch only a downstream symptom.
6. If authorized to fix, make the smallest correction and add a regression test.
7. Verify the affected vertical path and document any unverified dependencies.

Keep all reproduction data under `.runtime/`; do not alter global services or unrelated Docker resources. Separate confirmed facts from inference.

Report: `Root cause`, `Evidence`, `Fix` (or recommended fix), `Verification`, and `Remaining risk`.

