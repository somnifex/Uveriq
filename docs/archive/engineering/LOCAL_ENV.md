# Local Environment

## Repository Boundary

Run all development commands from the repository root. Project data, test output, caches, logs, and temporary files must remain in this directory. Use `.runtime/tmp/` for scratch output.

## Python with uv

The only Python environment is:

```text
<repo>/.venv
```

Expected workflow after `pyproject.toml` exists:

```bash
uv sync
uv run python ...
uv run pytest
```

Do not activate or modify global Python, install with `pip --user`, use Conda, or write outside the repository. Dependencies and locks belong in `pyproject.toml` and `uv.lock`.

## Node

If a Node application is introduced, select one package manager in an ADR or bootstrap work item, keep dependencies local, and commit its lockfile. Do not install project packages globally.

## Infrastructure in WSL Docker

PostgreSQL, OpenSearch, object storage, graph databases, and supporting services may run only in the existing WSL Docker environment through a project-owned `infra/docker-compose.dev.yml`.

Use only the pinned services, ports, health checks, and resource limits in `infra/docker-compose.dev.yml` under the `uveriq-dev` project name. Development service data uses container `tmpfs` and is discarded on scoped `down`; never reuse or prune resources from other projects.

## Runtime Layout

Suggested locations, created only when needed:

```text
.runtime/tmp/
.runtime/logs/
    .runtime/test/
```

`.runtime/`, `.venv/`, and `.env` are ignored by Git.

## Model Configuration

Copy `.env.example` to `.env` and provide local test values. Runtime code loads settings from the root `.env`; committed files contain no real keys. Never print full authorization headers or secret values.

The provider groups are embedding, rerank, LLM, and vision. Missing optional provider settings should produce a clear configuration error or disable that capability according to the active work item.
