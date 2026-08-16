from __future__ import annotations

from uuid import UUID, uuid4

import psycopg

from pi_rag.ingestion import KnowledgeBaseAccessError
from pi_rag.retrieval import IndexDocument, IndexGeneration


class PostgresIndexGenerationRepository:
    backend = "opensearch-bm25"
    schema_version = "1"
    index_name = "pi-rag-chunks-v1"

    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def prepare(
        self, *, tenant_id: UUID, projection_id: UUID, build_key: str
    ) -> IndexGeneration:
        proposed_id = uuid4()
        with psycopg.connect(self._database_url) as connection:
            authorized = connection.execute(
                """
                select p.id, v.id
                from chunk_projections p
                join canonical_documents c on c.id = p.canonical_document_id
                join document_versions v on v.id = c.document_version_id
                join documents d on d.id = v.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                where p.id = %s and p.status = 'ready' and k.tenant_id = %s
                """,
                (projection_id, tenant_id),
            ).fetchone()
            if authorized is None:
                raise KnowledgeBaseAccessError("Ready chunk projection is unavailable.")
            generation = connection.execute(
                """
                insert into index_generations
                    (id, chunk_projection_id, document_version_id, backend,
                     schema_version, index_name, build_key, status)
                values (%s, %s, %s, %s, %s, %s, %s, 'building')
                on conflict (chunk_projection_id, backend, schema_version, build_key)
                do update set
                    status = case when index_generations.status = 'ready'
                                  then 'ready' else 'building' end,
                    last_error_code = case when index_generations.status = 'ready'
                                           then index_generations.last_error_code else null end,
                    updated_at = now()
                returning id, index_name, status
                """,
                (
                    proposed_id,
                    projection_id,
                    authorized[1],
                    self.backend,
                    self.schema_version,
                    self.index_name,
                    build_key,
                ),
            ).fetchone()
            rows = connection.execute(
                """
                select g.id, ch.id, ch.parent_chunk_id, p.id, c.id, d.id, v.id,
                       k.tenant_id, k.id, d.title, ch.kind, ch.content, ch.token_count
                from index_generations g
                join chunk_projections p on p.id = g.chunk_projection_id
                join chunks ch on ch.chunk_projection_id = p.id and ch.kind in ('leaf', 'child')
                join canonical_documents c on c.id = p.canonical_document_id
                join document_versions v on v.id = c.document_version_id
                join documents d on d.id = v.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                where g.id = %s order by ch.ordinal
                """,
                (generation[0],),
            ).fetchall()
        return IndexGeneration(
            generation[0],
            generation[1],
            generation[2],
            tuple(IndexDocument(*row) for row in rows),
        )

    def succeed(self, generation_id: UUID, item_count: int) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                update index_generations set status = 'ready', item_count = %s,
                    last_error_code = null, updated_at = now() where id = %s
                """,
                (item_count, generation_id),
            )

    def fail(self, generation_id: UUID, error_code: str) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                update index_generations set status = 'failed', last_error_code = %s,
                    updated_at = now() where id = %s
                """,
                (error_code, generation_id),
            )


class PostgresPublicationRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def published_generation_ids(
        self, *, tenant_id: UUID, knowledge_base_id: UUID
    ) -> tuple[UUID, ...]:
        with psycopg.connect(self._database_url) as connection:
            rows = connection.execute(
                """
                select p.lexical_generation_id
                from document_publications p
                join documents d on d.id = p.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                join index_generations g on g.id = p.lexical_generation_id
                where k.id = %s and k.tenant_id = %s
                  and g.backend = 'opensearch-bm25' and g.status = 'ready'
                order by p.document_id
                """,
                (knowledge_base_id, tenant_id),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def published_vector_generation_ids(
        self, *, tenant_id: UUID, knowledge_base_id: UUID, backend: str
    ) -> tuple[UUID, ...]:
        with psycopg.connect(self._database_url) as connection:
            rows = connection.execute(
                """
                select p.vector_generation_id
                from document_publications p
                join documents d on d.id = p.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                join index_generations g on g.id = p.vector_generation_id
                where k.id = %s and k.tenant_id = %s
                  and g.backend = %s and g.status = 'ready'
                order by p.document_id
                """,
                (knowledge_base_id, tenant_id, backend),
            ).fetchall()
        return tuple(row[0] for row in rows)
