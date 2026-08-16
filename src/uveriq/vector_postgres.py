from __future__ import annotations

import hashlib
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from uveriq.ingestion import IngestionIntegrityError, KnowledgeBaseAccessError
from uveriq.retrieval import IndexDocument
from uveriq.vector_retrieval import (
    EmbeddingIdentity,
    VectorPlan,
    embedding_backend,
    embedding_index_name,
)


def _content_sha256(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


class PostgresVectorRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def prepare(
        self,
        *,
        tenant_id: UUID,
        projection_id: UUID,
        identity: EmbeddingIdentity,
        build_key: str,
    ) -> VectorPlan:
        if not build_key:
            raise ValueError("Vector build key is required")
        backend = embedding_backend(identity)
        index_name = embedding_index_name(identity)
        with psycopg.connect(self._database_url) as connection:
            authorized = connection.execute(
                """
                select p.id, v.id from chunk_projections p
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
                values (%s, %s, %s, %s, '1', %s, %s, 'building')
                on conflict (chunk_projection_id, backend, schema_version, build_key)
                do update set
                    status = case when index_generations.status = 'ready'
                                  then 'ready' else 'building' end,
                    last_error_code = case when index_generations.status = 'ready'
                                           then index_generations.last_error_code else null end,
                    updated_at = now()
                returning id, index_name, status
                """,
                (uuid4(), projection_id, authorized[1], backend, index_name, build_key),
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
            documents = tuple(IndexDocument(*row) for row in rows)
            vectors: dict[UUID, tuple[float, ...]] = {}
            for document in documents:
                record = connection.execute(
                    """
                    select vector from embedding_records
                    where chunk_id = %s and provider = %s and model = %s
                      and model_version = %s and dimensions = %s and content_sha256 = %s
                    """,
                    (
                        document.chunk_id,
                        identity.provider,
                        identity.model,
                        identity.model_version,
                        identity.dimensions,
                        _content_sha256(document.content),
                    ),
                ).fetchone()
                if record is not None:
                    vectors[document.chunk_id] = tuple(float(value) for value in record[0])
        return VectorPlan(generation[0], generation[1], generation[2], documents, vectors)

    def save_vectors(
        self,
        identity: EmbeddingIdentity,
        documents: tuple[IndexDocument, ...],
        vectors: tuple[tuple[float, ...], ...],
    ) -> None:
        with psycopg.connect(self._database_url) as connection:
            for document, vector in zip(documents, vectors, strict=True):
                content_hash = _content_sha256(document.content)
                connection.execute(
                    """
                    insert into embedding_records
                        (id, chunk_id, provider, model, model_version, dimensions,
                         content_sha256, vector)
                    values (%s, %s, %s, %s, %s, %s, %s, %s)
                    on conflict
                        (chunk_id, provider, model, model_version, dimensions, content_sha256)
                    do nothing
                    """,
                    (
                        uuid4(),
                        document.chunk_id,
                        identity.provider,
                        identity.model,
                        identity.model_version,
                        identity.dimensions,
                        content_hash,
                        Jsonb(list(vector)),
                    ),
                )
                stored = connection.execute(
                    """
                    select vector from embedding_records
                    where chunk_id = %s and provider = %s and model = %s
                      and model_version = %s and dimensions = %s and content_sha256 = %s
                    """,
                    (
                        document.chunk_id,
                        identity.provider,
                        identity.model,
                        identity.model_version,
                        identity.dimensions,
                        content_hash,
                    ),
                ).fetchone()[0]
                if tuple(float(value) for value in stored) != vector:
                    raise IngestionIntegrityError("Cached embedding differs for the same identity.")

    def succeed(self, generation_id: UUID, item_count: int) -> None:
        self._set_status(generation_id, "ready", item_count, None)

    def fail(self, generation_id: UUID, error_code: str) -> None:
        self._set_status(generation_id, "failed", 0, error_code)

    def _set_status(
        self,
        generation_id: UUID,
        status: str,
        item_count: int,
        error_code: str | None,
    ) -> None:
        with psycopg.connect(self._database_url) as connection:
            connection.execute(
                """
                update index_generations set status = %s, item_count = %s,
                    last_error_code = %s, updated_at = now() where id = %s
                """,
                (status, item_count, error_code, generation_id),
            )
