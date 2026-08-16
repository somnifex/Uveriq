from __future__ import annotations

from uuid import UUID, uuid4

import psycopg

from pi_rag.chunking import (
    CanonicalNodeInput,
    ChunkDraft,
    ChunkSpanDraft,
    ProjectionDraft,
    ProjectionInput,
    ProjectionIntegrityError,
    ProjectionResult,
)
from pi_rag.domain import ChunkingStrategy
from pi_rag.ingestion import KnowledgeBaseAccessError


class PostgresProjectionRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def load(
        self,
        *,
        tenant_id: UUID,
        canonical_document_id: UUID,
        ingestion_profile_id: UUID,
    ) -> ProjectionInput:
        with psycopg.connect(self._database_url) as connection:
            profile = connection.execute(
                """
                select p.strategy, p.configuration, p.configuration_sha256
                from canonical_documents c
                join document_versions v on v.id = c.document_version_id
                join documents d on d.id = v.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                join ingestion_profiles p on p.knowledge_base_id = k.id
                where c.id = %s and p.id = %s and k.tenant_id = %s
                """,
                (canonical_document_id, ingestion_profile_id, tenant_id),
            ).fetchone()
            nodes = connection.execute(
                """
                select id, ordinal, content
                from document_nodes
                where canonical_document_id = %s
                order by ordinal
                """,
                (canonical_document_id,),
            ).fetchall() if profile is not None else []
        if profile is None:
            raise KnowledgeBaseAccessError("Canonical document or profile is unavailable.")
        return ProjectionInput(
            canonical_document_id=canonical_document_id,
            ingestion_profile_id=ingestion_profile_id,
            strategy=ChunkingStrategy(profile[0]),
            configuration=dict(profile[1]),
            configuration_sha256=profile[2],
            nodes=tuple(CanonicalNodeInput(*row) for row in nodes),
        )

    def persist(self, source: ProjectionInput, draft: ProjectionDraft) -> ProjectionResult:
        proposed_id = uuid4()
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                """
                insert into chunk_projections
                    (id, canonical_document_id, ingestion_profile_id, chunker_name,
                     chunker_version, configuration_sha256, status)
                values (%s, %s, %s, %s, %s, %s, 'building')
                on conflict
                    (canonical_document_id, ingestion_profile_id, chunker_name,
                     chunker_version, configuration_sha256)
                do update set chunker_name = excluded.chunker_name
                returning id
                """,
                (
                    proposed_id,
                    source.canonical_document_id,
                    source.ingestion_profile_id,
                    draft.chunker_name,
                    draft.chunker_version,
                    draft.configuration_sha256,
                ),
            ).fetchone()
            projection_id = row[0]
            existing = self._load_chunks(connection, projection_id)
            if existing:
                if existing != draft.chunks:
                    raise ProjectionIntegrityError(
                        "Existing projection does not match deterministic chunk output."
                    )
                return ProjectionResult(projection_id, len(existing), created=False)

            chunk_ids = [uuid4() for _ in draft.chunks]
            for chunk_ordinal, chunk in enumerate(draft.chunks):
                chunk_id = chunk_ids[chunk_ordinal]
                parent_id = (
                    None if chunk.parent_ordinal is None else chunk_ids[chunk.parent_ordinal]
                )
                connection.execute(
                    """
                    insert into chunks
                        (id, chunk_projection_id, ordinal, content, token_count, kind, parent_chunk_id)
                    values (%s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        chunk_id,
                        projection_id,
                        chunk_ordinal,
                        chunk.content,
                        chunk.token_count,
                        chunk.kind,
                        parent_id,
                    ),
                )
                for span_ordinal, span in enumerate(chunk.spans):
                    connection.execute(
                        """
                        insert into chunk_spans
                            (id, chunk_id, document_node_id, ordinal, start_char, end_char)
                        values (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            uuid4(),
                            chunk_id,
                            span.document_node_id,
                            span_ordinal,
                            span.start_char,
                            span.end_char,
                        ),
                    )
            connection.execute(
                "update chunk_projections set status = 'ready' where id = %s",
                (projection_id,),
            )
        return ProjectionResult(projection_id, len(draft.chunks), created=projection_id == proposed_id)

    @staticmethod
    def _load_chunks(connection: psycopg.Connection, projection_id: UUID) -> tuple[ChunkDraft, ...]:
        rows = connection.execute(
            """
            select c.id, c.content, c.token_count, c.kind, parent.ordinal
            from chunks c
            left join chunks parent on parent.id = c.parent_chunk_id
            where c.chunk_projection_id = %s
            order by c.ordinal
            """,
            (projection_id,),
        ).fetchall()
        chunks = []
        for chunk_id, content, token_count, kind, parent_ordinal in rows:
            spans = connection.execute(
                """
                select document_node_id, start_char, end_char
                from chunk_spans
                where chunk_id = %s
                order by ordinal
                """,
                (chunk_id,),
            ).fetchall()
            chunks.append(
                ChunkDraft(
                    content,
                    token_count,
                    tuple(ChunkSpanDraft(*span) for span in spans),
                    kind,
                    parent_ordinal,
                )
            )
        return tuple(chunks)
