from __future__ import annotations

from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from pi_rag.ingestion.canonicalization import (
    CanonicalDraft,
    CanonicalizationResult,
    SourceForCanonicalization,
)
from pi_rag.ingestion.source_retention import IngestionIntegrityError, KnowledgeBaseAccessError


class PostgresCanonicalRepository:
    def __init__(self, database_url: str) -> None:
        self._database_url = database_url

    def load_source(self, *, tenant_id: UUID, source_file_id: UUID) -> SourceForCanonicalization:
        with psycopg.connect(self._database_url) as connection:
            row = connection.execute(
                """
                select s.id, s.document_version_id, s.object_key, s.media_type, s.checksum_sha256
                from source_files s
                join document_versions v on v.id = s.document_version_id
                join documents d on d.id = v.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                where s.id = %s and k.tenant_id = %s
                """,
                (source_file_id, tenant_id),
            ).fetchone()
        if row is None:
            raise KnowledgeBaseAccessError("Source file is unavailable.")
        return SourceForCanonicalization(*row)

    def persist(
        self,
        source: SourceForCanonicalization,
        draft: CanonicalDraft,
    ) -> CanonicalizationResult:
        if not draft.nodes:
            raise IngestionIntegrityError("Canonical document must contain nodes.")

        proposed_id = uuid4()
        with psycopg.connect(self._database_url) as connection:
            canonical_id = connection.execute(
                """
                insert into canonical_documents
                    (id, document_version_id, canonical_format, schema_version, parser_name, parser_version)
                values (%s, %s, %s, %s, %s, %s)
                on conflict
                    (document_version_id, canonical_format, schema_version, parser_name, parser_version)
                do update set parser_name = excluded.parser_name
                returning id
                """,
                (
                    proposed_id,
                    source.document_version_id,
                    draft.canonical_format,
                    draft.schema_version,
                    draft.parser_name,
                    draft.parser_version,
                ),
            ).fetchone()[0]
            rows = connection.execute(
                """
                select kind, content, source_location
                from document_nodes
                where canonical_document_id = %s
                order by ordinal
                """,
                (canonical_id,),
            ).fetchall()
            if rows:
                expected = [
                    (node.kind, node.content, dict(node.source_location)) for node in draft.nodes
                ]
                if rows != expected:
                    raise IngestionIntegrityError(
                        "Existing canonical nodes do not match the parser output."
                    )
                return CanonicalizationResult(canonical_id, len(rows), created=False)

            for ordinal, node in enumerate(draft.nodes):
                connection.execute(
                    """
                    insert into document_nodes
                        (id, canonical_document_id, ordinal, kind, content, source_location)
                    values (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        uuid4(),
                        canonical_id,
                        ordinal,
                        node.kind,
                        node.content,
                        Jsonb(dict(node.source_location)),
                    ),
                )
            return CanonicalizationResult(canonical_id, len(draft.nodes), created=canonical_id == proposed_id)
