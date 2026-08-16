from uuid import UUID, uuid4

import pytest

from uveriq.domain import CitationLocator, SearchRoute, search_response_to_wire
from uveriq.evidence import EvidenceIntegrityError, EvidenceResponseAssembler, MaterializedEvidence
from uveriq.retrieval import DocumentCandidate

TENANT_ID = UUID("10000000-0000-0000-0000-000000001301")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000001301")


class FakeEvidenceRepository:
    def __init__(self, values: dict[UUID, MaterializedEvidence]) -> None:
        self.values = values
        self.requested: tuple[UUID, ...] = ()

    def materialize(self, *, chunk_ids: tuple[UUID, ...], **scope):
        self.requested = chunk_ids
        return tuple(self.values[chunk_id] for chunk_id in chunk_ids)


def test_response_assembles_distinct_results_citations_and_sources_with_budget() -> None:
    document_id, version_id, source_id = uuid4(), uuid4(), uuid4()
    chunks = (uuid4(), uuid4(), uuid4())
    values = {
        chunk_id: MaterializedEvidence(
            uuid4(),
            chunk_id,
            document_id,
            version_id,
            source_id,
            "policy.pdf",
            "application/pdf",
            1024,
            f"quote {index}",
            index,
            None,
            CitationLocator("page", page=index),
        )
        for index, chunk_id in enumerate(chunks, start=1)
    }
    repository = FakeEvidenceRepository(values)
    candidate = DocumentCandidate(
        document_id,
        version_id,
        "Policy",
        0.9,
        chunks,
        "candidate snippet",
    )

    response = EvidenceResponseAssembler(repository, evidence_per_document=2).assemble(
        query="retention",
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        candidates=(candidate,),
        route=SearchRoute.FAST,
        request_id="request-fixture",
    )
    wire = search_response_to_wire(response)

    assert repository.requested == chunks[:2]
    assert len(response.results) == 1
    assert len(response.citations) == 2
    assert len(response.source_files) == 1
    assert response.results[0].citation_ids == tuple(item.id for item in response.citations)
    assert all(item.evidence_ids for item in response.citations)
    assert response.source_files[0].access_path == f"/v1/source-files/{source_id}"
    assert response.meta.trace[0].tool == "evidence_read"
    assert set(wire) == {"query", "results", "citations", "source_files", "meta"}


def test_empty_candidates_produce_empty_valid_response() -> None:
    response = EvidenceResponseAssembler(FakeEvidenceRepository({})).assemble(
        query="nothing",
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        candidates=(),
    )
    assert response.results == response.citations == response.source_files == ()


def test_response_rejects_evidence_from_a_different_document_version() -> None:
    document_id = uuid4()
    candidate_version_id = uuid4()
    evidence_version_id = uuid4()
    chunk_id = uuid4()
    repository = FakeEvidenceRepository(
        {
            chunk_id: MaterializedEvidence(
                uuid4(),
                chunk_id,
                document_id,
                evidence_version_id,
                uuid4(),
                "policy.pdf",
                "application/pdf",
                1024,
                "canonical quote",
                1,
                "Policy",
                CitationLocator("page", page=1),
            )
        }
    )
    candidate = DocumentCandidate(
        document_id,
        candidate_version_id,
        "Policy",
        0.9,
        (chunk_id,),
        "candidate snippet",
    )

    with pytest.raises(EvidenceIntegrityError, match="version"):
        EvidenceResponseAssembler(repository).assemble(
            query="retention",
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            candidates=(candidate,),
        )
