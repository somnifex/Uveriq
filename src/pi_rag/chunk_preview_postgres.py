from __future__ import annotations

from uuid import UUID

import psycopg

from pi_rag.chunk_preview import ChunkPreview, PreviewChunk, PreviewSpan
from pi_rag.ingestion import KnowledgeBaseAccessError


class PostgresChunkPreviewRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def read(self, *, tenant_id: UUID, projection_id: UUID) -> ChunkPreview:
        with psycopg.connect(self._database_url) as connection:
            allowed = connection.execute(
                """
                select p.id
                from chunk_projections p
                join canonical_documents c on c.id = p.canonical_document_id
                join document_versions v on v.id = c.document_version_id
                join documents d on d.id = v.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                where p.id = %s and p.status = 'ready' and k.tenant_id = %s
                """,
                (projection_id, tenant_id),
            ).fetchone()
            if allowed is None:
                raise KnowledgeBaseAccessError("Chunk projection is unavailable.")
            chunks = connection.execute(
                """
                select id, ordinal, kind, parent_chunk_id, content, token_count
                from chunks where chunk_projection_id = %s order by ordinal
                """,
                (projection_id,),
            ).fetchall()
            previews = []
            for chunk in chunks:
                spans = connection.execute(
                    """
                    select s.document_node_id, s.start_char, s.end_char, n.source_location
                    from chunk_spans s
                    join document_nodes n on n.id = s.document_node_id
                    where s.chunk_id = %s order by s.ordinal
                    """,
                    (chunk[0],),
                ).fetchall()
                previews.append(PreviewChunk(*chunk, tuple(PreviewSpan(*span) for span in spans)))
        return ChunkPreview(projection_id, tuple(previews))
