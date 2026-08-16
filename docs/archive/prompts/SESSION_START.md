# Session Start Prompt

You are continuing development in this repository.

1. Read root `AGENTS.md` completely.
2. Inspect the current tree and repository status before proposing changes.
3. Read the active work item: `{{WORK_ITEM_PATH}}`.
4. Read only the architecture and ADR files named by that work item.
5. Inspect relevant implementation and tests; do not load the entire documentation tree.
6. State the task goal, current state, smallest next milestone, risks, and verification plan in a concise update.
7. Stop and report any conflict between the work item, repository state, and durable architecture before editing.

Preserve existing work. Keep Python in the root `uv` `.venv`, runtime artifacts in `.runtime/`, infrastructure in project-owned WSL Docker Compose, and secrets in root `.env`. Do not change global machine state.

Proceed with the active task once the requirements are discoverable. Ask only when a missing choice would materially change the result.

