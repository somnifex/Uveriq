from __future__ import annotations

from uuid import uuid4

import psycopg
from psycopg.types.json import Jsonb

from pi_rag.ingestion import KnowledgeBaseAccessError
from pi_rag.profiles import ProfileResult, ProfileSpec


class PostgresProfileRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def create(self, spec: ProfileSpec, configuration_hash: str) -> ProfileResult:
        with psycopg.connect(self._database_url) as connection:
            authorized = connection.execute(
                "select id from knowledge_bases where id = %s and tenant_id = %s for update",
                (spec.knowledge_base_id, spec.tenant_id),
            ).fetchone()
            if authorized is None:
                raise KnowledgeBaseAccessError("Knowledge base is unavailable.")
            existing = connection.execute(
                """
                select id, version, configuration_sha256, created_at
                from ingestion_profiles
                where knowledge_base_id = %s and name = %s and strategy = %s
                  and configuration_sha256 = %s
                """,
                (
                    spec.knowledge_base_id,
                    spec.name,
                    spec.strategy.value,
                    configuration_hash,
                ),
            ).fetchone()
            if existing is not None:
                return ProfileResult(*existing, created=False)
            version = connection.execute(
                """
                select coalesce(max(version), 0) + 1
                from ingestion_profiles
                where knowledge_base_id = %s and name = %s
                """,
                (spec.knowledge_base_id, spec.name),
            ).fetchone()[0]
            row = connection.execute(
                """
                insert into ingestion_profiles
                    (id, knowledge_base_id, name, version, strategy,
                     configuration, configuration_sha256)
                values (%s, %s, %s, %s, %s, %s, %s)
                returning id, version, configuration_sha256, created_at
                """,
                (
                    uuid4(),
                    spec.knowledge_base_id,
                    spec.name,
                    version,
                    spec.strategy.value,
                    Jsonb(spec.configuration),
                    configuration_hash,
                ),
            ).fetchone()
        return ProfileResult(*row, created=True)
