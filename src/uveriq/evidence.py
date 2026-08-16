from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID, uuid4

from uveriq.domain import (
    Citation,
    CitationLocator,
    SearchMeta,
    SearchResponse,
    SearchResult,
    SearchRoute,
    SearchTraceStep,
    SourceFileDescriptor,
    TraceStatus,
)
from uveriq.retrieval import DocumentCandidate


class EvidenceIntegrityError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class MaterializedEvidence:
    evidence_id: UUID
    chunk_id: UUID
    document_id: UUID
    document_version_id: UUID
    source_file_id: UUID
    original_filename: str
    media_type: str
    byte_size: int
    quote: str
    page: int | None
    section: str | None
    locator: CitationLocator


class EvidenceRepository(Protocol):
    def materialize(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        chunk_ids: tuple[UUID, ...],
    ) -> tuple[MaterializedEvidence, ...]: ...


class EvidenceResponseAssembler:
    def __init__(self, repository: EvidenceRepository, *, evidence_per_document: int = 2) -> None:
        if evidence_per_document < 1 or evidence_per_document > 10:
            raise ValueError("Evidence budget is invalid")
        self._repository = repository
        self._evidence_per_document = evidence_per_document

    def resolve(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        chunk_ids: tuple[UUID, ...],
    ) -> tuple[MaterializedEvidence, ...]:
        return self._repository.materialize(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            chunk_ids=chunk_ids,
        )

    def assemble(
        self,
        *,
        query: str,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        candidates: tuple[DocumentCandidate, ...],
        route: SearchRoute = SearchRoute.FAST,
        request_id: str | None = None,
    ) -> SearchResponse:
        started = time.monotonic()
        selected = tuple(
            chunk_id
            for candidate in candidates
            for chunk_id in candidate.chunk_ids[: self._evidence_per_document]
        )
        materialized = self.resolve(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            chunk_ids=selected,
        )
        by_chunk = {item.chunk_id: item for item in materialized}
        citations: list[Citation] = []
        sources: dict[UUID, SourceFileDescriptor] = {}
        results: list[SearchResult] = []
        for candidate in candidates:
            citation_ids = []
            for chunk_id in candidate.chunk_ids[: self._evidence_per_document]:
                evidence = by_chunk.get(chunk_id)
                if evidence is None:
                    continue
                if (
                    evidence.document_id != candidate.document_id
                    or evidence.document_version_id != candidate.document_version_id
                ):
                    raise EvidenceIntegrityError(
                        "Retrieved Evidence does not match its result document version."
                    )
                citation_id = f"citation-{evidence.evidence_id}"
                citation_ids.append(citation_id)
                citations.append(
                    Citation(
                        citation_id,
                        (evidence.evidence_id,),
                        evidence.source_file_id,
                        evidence.quote,
                        evidence.page,
                        evidence.section,
                        evidence.locator,
                    )
                )
                sources.setdefault(
                    evidence.source_file_id,
                    SourceFileDescriptor(
                        evidence.source_file_id,
                        evidence.document_version_id,
                        evidence.original_filename,
                        evidence.media_type,
                        evidence.byte_size,
                        f"/v1/source-files/{evidence.source_file_id}",
                    ),
                )
            results.append(
                SearchResult(
                    candidate.document_id,
                    candidate.document_version_id,
                    candidate.title,
                    candidate.score,
                    tuple(citation_ids),
                    candidate.snippet,
                )
            )
        duration_ms = max(0, int((time.monotonic() - started) * 1000))
        return SearchResponse(
            query,
            tuple(results),
            tuple(citations),
            tuple(sources.values()),
            SearchMeta(
                request_id or str(uuid4()),
                route,
                duration_ms,
                (),
                (
                    SearchTraceStep(
                        "evidence_read",
                        TraceStatus.SUCCEEDED,
                        duration_ms,
                        len(materialized),
                        f"documents={len(candidates)}",
                    ),
                ),
            ),
        )
