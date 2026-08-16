from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

import psycopg

from uveriq.evidence import EvidenceRepository
from uveriq.graph import GraphIndexService, GraphProjection
from uveriq.graph_extractor import ExtractedEvidence, GraphExtractionError, GraphExtractor
from uveriq.ingestion import KnowledgeBaseAccessError


@dataclass(frozen=True, slots=True)
class GraphIndexResult:
    projection: GraphProjection | None
    error_code: str | None


class GraphEvidenceLoader(Protocol):
    def load(
        self, *, tenant_id: UUID, knowledge_base_id: UUID, canonical_document_id: UUID
    ) -> tuple[ExtractedEvidence, ...]: ...


class PostgresGraphEvidenceLoader:
    def __init__(self, database_url: str, evidence_repository: EvidenceRepository | None = None) -> None:
        self._database_url = database_url
        self._evidence_repository = evidence_repository

    def load(
        self, *, tenant_id: UUID, knowledge_base_id: UUID, canonical_document_id: UUID
    ) -> tuple[ExtractedEvidence, ...]:
        with psycopg.connect(self._database_url) as connection:
            allowed = connection.execute(
                """
                select 1
                from canonical_documents c
                join document_versions v on v.id = c.document_version_id
                join documents d on d.id = v.document_id
                join knowledge_bases k on k.id = d.knowledge_base_id
                where c.id = %s and k.id = %s and k.tenant_id = %s
                """,
                (canonical_document_id, knowledge_base_id, tenant_id),
            ).fetchone()
            if allowed is None:
                raise KnowledgeBaseAccessError("Canonical document is unavailable.")
            rows = connection.execute(
                """
                select e.id, e.text
                from evidence e
                where e.canonical_document_id = %s
                order by e.id
                """,
                (canonical_document_id,),
            ).fetchall()
        if not rows and self._evidence_repository is not None:
            self._materialize_evidence(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                canonical_document_id=canonical_document_id,
            )
            return self.load(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                canonical_document_id=canonical_document_id,
            )
        return tuple(ExtractedEvidence(row[0], row[1]) for row in rows)

    def _materialize_evidence(
        self, *, tenant_id: UUID, knowledge_base_id: UUID, canonical_document_id: UUID
    ) -> None:
        with psycopg.connect(self._database_url) as connection:
            chunk_rows = connection.execute(
                """
                select ch.id
                from chunks ch
                join chunk_projections p on p.id = ch.chunk_projection_id
                where p.canonical_document_id = %s and p.status = 'ready'
                order by ch.id
                """,
                (canonical_document_id,),
            ).fetchall()
        chunk_ids = tuple(row[0] for row in chunk_rows)
        if not chunk_ids or self._evidence_repository is None:
            return
        self._evidence_repository.materialize(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            chunk_ids=chunk_ids,
        )


class DeliveryGraphIndexer:
    def __init__(
        self,
        *,
        evidence_loader: GraphEvidenceLoader,
        extractor: GraphExtractor,
        index_service: GraphIndexService,
    ) -> None:
        self._evidence_loader = evidence_loader
        self._extractor = extractor
        self._index_service = index_service

    def index(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        canonical_document_id: UUID,
    ) -> GraphIndexResult:
        try:
            evidence = self._evidence_loader.load(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                canonical_document_id=canonical_document_id,
            )
        except KnowledgeBaseAccessError:
            return GraphIndexResult(None, "evidence_unavailable")
        if not evidence:
            return GraphIndexResult(None, "no_evidence")
        try:
            draft = self._extractor.extract(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                canonical_document_id=canonical_document_id,
                evidence=evidence,
            )
        except GraphExtractionError:
            return GraphIndexResult(None, "extraction_failed")
        if not draft.entities or not draft.relationships:
            return GraphIndexResult(None, "empty_draft")
        try:
            projection = self._index_service.index(
                tenant_id=tenant_id,
                knowledge_base_id=knowledge_base_id,
                processor=self._extractor.processor,
                entities=draft.entities,
                relationships=draft.relationships,
                mentions=draft.mentions,
                aliases=draft.aliases,
            )
        except Exception:
            return GraphIndexResult(None, "index_failed")
        return GraphIndexResult(projection, None)
