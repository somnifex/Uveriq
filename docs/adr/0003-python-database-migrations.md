# ADR-0003: Python-Owned Database Migrations

Status: accepted
Date: 2026-08-15

## Context

The platform needs reproducible PostgreSQL schema changes before canonical domain tables are introduced. Both Python and TypeScript runtimes exist, so schema ownership must remain unambiguous.

## Decision

- Use Alembic with SQLAlchemy and psycopg for PostgreSQL migrations.
- Keep migration revisions under `migrations/` and lock all packages through the root `uv` environment.
- Give the Python data plane sole migration ownership; TypeScript services consume the schema but do not maintain a second migration history.
- Run integration migrations through the project Compose network with the pinned official `ghcr.io/astral-sh/uv:0.11.28-python3.12-trixie-slim` image. Integration mode rejects any database host or database name that does not match its explicit project declaration.

## Consequences

Schema changes require an Alembic revision and can be reproduced from an empty disposable database. A small migration image is built from the locked Python environment, while application containers and deployment orchestration remain future work.
