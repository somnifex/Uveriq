from __future__ import annotations

import hashlib
import json
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from pi_rag.domain import locator_from_location
from pi_rag.evidence import MaterializedEvidence
from pi_rag.ingestion import IngestionIntegrityError, KnowledgeBaseAccessError


class PostgresEvidenceRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def materialize(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        chunk_ids: tuple[UUID, ...],
    ) -> tuple[MaterializedEvidence, ...]:
        if not chunk_ids:
            return ()
        ordered = tuple(dict.fromkeys(chunk_ids))
        with psycopg.connect(self._database_url) as connection:
            contexts = self._fetch_contexts(
                connection, chunk_ids=ordered, knowledge_base_id=knowledge_base_id, tenant_id=tenant_id
            )
            if contexts is None:
                raise KnowledgeBaseAccessError("Retrieval chunk is unavailable.")
            spans_by_chunk = self._fetch_spans(connection, chunk_ids=ordered)
            results: list[MaterializedEvidence] = []
            for chunk_id in ordered:
                context = contexts.get(chunk_id)
                spans = spans_by_chunk.get(chunk_id, ())
                if context is None:
                    raise KnowledgeBaseAccessError("Retrieval chunk is unavailable.")
                evidence = self._materialize_one(connection, chunk_id=chunk_id, context=context, spans=spans)
                results.append(evidence)
        by_chunk = {item.chunk_id: item for item in results}
        return tuple(by_chunk[chunk_id] for chunk_id in ordered)

    def _fetch_contexts(
        self,
        connection: psycopg.Connection,
        *,
        chunk_ids: tuple[UUID, ...],
        knowledge_base_id: UUID,
        tenant_id: UUID,
    ) -> dict[UUID, tuple] | None:
        rows = connection.execute(
            """
            select ch.id, ch.content, c.id, d.id, v.id, s.id, s.original_filename,
                   s.media_type, s.byte_size
            from chunks ch
            join chunk_projections p on p.id = ch.chunk_projection_id
            join canonical_documents c on c.id = p.canonical_document_id
            join document_versions v on v.id = c.document_version_id
            join documents d on d.id = v.document_id
            join knowledge_bases k on k.id = d.knowledge_base_id
            join source_files s on s.document_version_id = v.id
            join document_publications publication
              on publication.document_id = d.id
             and publication.document_version_id = v.id
            where ch.id = any(%s) and k.id = %s and k.tenant_id = %s
              and p.status = 'ready'
            """,
            (list(chunk_ids), knowledge_base_id, tenant_id),
        ).fetchall()
        if not rows:
            return None
        return {row[0]: row[1:] for row in rows}

    def _fetch_spans(
        self,
        connection: psycopg.Connection,
        *,
        chunk_ids: tuple[UUID, ...],
    ) -> dict[UUID, tuple[tuple, ...]]:
        rows = connection.execute(
            """
            select cs.chunk_id, n.id, cs.start_char, cs.end_char, n.content, n.source_location
            from chunk_spans cs
            join document_nodes n on n.id = cs.document_node_id
            where cs.chunk_id = any(%s)
            order by cs.chunk_id, cs.ordinal
            """,
            (list(chunk_ids),),
        ).fetchall()
        grouped: dict[UUID, list[tuple]] = {}
        for row in rows:
            grouped.setdefault(row[0], []).append(row[1:])
        return {chunk_id: tuple(spans) for chunk_id, spans in grouped.items()}

    def _materialize_one(
        self,
        connection: psycopg.Connection,
        *,
        chunk_id: UUID,
        context: tuple,
        spans: tuple[tuple, ...],
    ) -> MaterializedEvidence:
        content = context[0]
        canonical_document_id = context[1]
        quote = "\n".join(
            node_content[start_char:end_char]
            for _, start_char, end_char, node_content, _ in spans
        )
        if not spans or quote != content:
            raise IngestionIntegrityError(
                "Retrieved chunk does not reconstruct from canonical spans."
            )
        identity = {
            "canonical_document_id": str(canonical_document_id),
            "spans": [
                [str(node_id), start_char, end_char]
                for node_id, start_char, end_char, _, _ in spans
            ],
        }
        evidence_key = hashlib.sha256(
            json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
        ).hexdigest()
        content_hash = hashlib.sha256(quote.encode("utf-8")).hexdigest()
        evidence_id = connection.execute(
            """
            insert into evidence
                (id, canonical_document_id, evidence_key_sha256, text, content_sha256)
            values (%s, %s, %s, %s, %s)
            on conflict (canonical_document_id, evidence_key_sha256)
            do update set evidence_key_sha256 = excluded.evidence_key_sha256
            returning id, text, content_sha256
            """,
            (uuid4(), canonical_document_id, evidence_key, quote, content_hash),
        ).fetchone()
        if evidence_id[1:] != (quote, content_hash):
            raise IngestionIntegrityError("Existing Evidence content differs for its spans.")
        self._insert_evidence_spans(
            connection, evidence_id=evidence_id[0], spans=spans
        )
        stored_spans = connection.execute(
            """
            select document_node_id, start_char, end_char, source_location
            from evidence_spans where evidence_id = %s order by ordinal
            """,
            (evidence_id[0],),
        ).fetchall()
        expected_spans = [
            (node_id, start_char, end_char, source_location)
            for node_id, start_char, end_char, _, source_location in spans
        ]
        if stored_spans != expected_spans:
            raise IngestionIntegrityError("Existing Evidence spans differ.")
        first_location = dict(spans[0][4])
        page = first_location.get("page")
        section = first_location.get("section")
        return MaterializedEvidence(
            evidence_id[0], chunk_id, context[2], context[3], context[4],
            context[5], context[6], context[7], quote,
            page if isinstance(page, int) else None,
            section if isinstance(section, str) else None,
            locator_from_location(first_location),
        )

    def _insert_evidence_spans(
        self,
        connection: psycopg.Connection,
        *,
        evidence_id: UUID,
        spans: tuple[tuple, ...],
    ) -> None:
        rows = [
            (
                uuid4(), evidence_id, node_id, ordinal,
                start_char, end_char, Jsonb(dict(source_location)),
            )
            for ordinal, (node_id, start_char, end_char, _, source_location) in enumerate(spans)
        ]
        with connection.cursor() as cursor:
            cursor.executemany(
                """
                insert into evidence_spans
                    (id, evidence_id, document_node_id, ordinal,
                     start_char, end_char, source_location)
                values (%s, %s, %s, %s, %s, %s, %s)
                on conflict (evidence_id, ordinal) do nothing
                """,
                rows,
            )
