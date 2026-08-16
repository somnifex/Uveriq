from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import create_engine, pool

repository_root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(repository_root / "src"))

from uveriq.db import validate_integration_database_target

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = None


def get_database_url() -> str:
    database_url = os.environ.get("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required to run migrations.")

    if os.environ.get("UVERIQ_MIGRATION_SCOPE") == "integration" or os.environ.get("PI_RAG_MIGRATION_SCOPE") == "integration":
        validate_integration_database_target(
            database_url,
            declared_host=os.environ.get("UVERIQ_INTEGRATION_DB_HOST") or os.environ.get("PI_RAG_INTEGRATION_DB_HOST", ""),
            declared_database=os.environ.get("UVERIQ_INTEGRATION_DB_NAME") or os.environ.get("PI_RAG_INTEGRATION_DB_NAME", ""),
        )

    return database_url


def run_migrations_offline() -> None:
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = create_engine(get_database_url(), poolclass=pool.NullPool)

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
