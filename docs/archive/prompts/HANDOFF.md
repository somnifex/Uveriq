# Handoff Prompt

Create `docs/handoffs/YYYY-MM-DD-TASK-XXXX.md` for the active incomplete work item. Read the work item, current tree/status, and actual verification output. Do not rely on memory alone.

Use this concise structure:

```markdown
# TASK-XXXX Handoff

Date: YYYY-MM-DD
Work item: docs/work-items/TASK-XXXX.md
Status: in-progress | blocked

## Completed
- Observable changes and key files.

## Verified
- Exact command: outcome.

## Current State
- What works, what fails, and reproducible conditions.

## Next Steps
1. Smallest ordered actions.

## Blockers and Decisions
- Required input or ADR, if any.

## Safety Notes
- Migrations, runtime data, feature flags, or rollback details.
```

Never include API keys, authorization headers, hidden reasoning, full private document content, or long logs. Link stable architecture/ADRs instead of copying them. Update the work item status and `docs/project/STATUS.md` if their factual state changed.

