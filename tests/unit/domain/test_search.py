import json
from uuid import uuid4

import pytest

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
    locator_from_location,
    search_response_to_wire,
)


def test_search_response_serializes_stable_backend_neutral_envelope() -> None:
    document_id = uuid4()
    version_id = uuid4()
    source_file_id = uuid4()
    evidence_id = uuid4()
    response = SearchResponse(
        query="retention policy",
        results=(
            SearchResult(
                document_id=document_id,
                document_version_id=version_id,
                title="Policy",
                score=0.91,
                citation_ids=("citation-1",),
            ),
        ),
        citations=(
            Citation(
                id="citation-1",
                evidence_ids=(evidence_id,),
                source_file_id=source_file_id,
                quote="Retain the original source.",
                page=2,
            ),
        ),
        source_files=(
            SourceFileDescriptor(
                id=source_file_id,
                document_version_id=version_id,
                filename="policy.pdf",
                media_type="application/pdf",
                byte_size=1024,
                access_path=f"/v1/source-files/{source_file_id}",
            ),
        ),
        meta=SearchMeta(
            request_id="request-1",
            route=SearchRoute.FAST,
            duration_ms=18,
            warnings=(),
            trace=(
                SearchTraceStep(
                    tool="hybrid_search",
                    status=TraceStatus.SUCCEEDED,
                    duration_ms=10,
                    result_count=1,
                    input_summary="knowledge_base=fixture",
                ),
            ),
        ),
    )

    payload = search_response_to_wire(response)
    assert tuple(payload) == ("query", "results", "citations", "source_files", "meta")
    assert payload["results"][0]["document_id"] == str(document_id)
    assert payload["citations"][0]["evidence_ids"] == [str(evidence_id)]
    assert payload["source_files"][0]["id"] == str(source_file_id)
    assert payload["meta"]["route"] == "fast"
    assert "reasoning" not in payload["meta"]["trace"][0]
    json.dumps(payload)


@pytest.mark.parametrize(
    ("location", "quality"),
    [
        ({"page": 2, "bbox": [0, 0, 100, 20]}, "page"),
        ({"page": 2}, "page"),
        ({"line_start": 3, "line_end": 5}, "line"),
        ({"section": "Retention"}, "section"),
        ({}, "unavailable"),
    ],
)
def test_locator_quality_derives_from_source_location(location, quality) -> None:
    locator = locator_from_location(location)

    assert locator.quality == quality
    assert isinstance(locator.bbox, tuple) if location.get("bbox") else locator.bbox is None


def test_locator_drops_non_numeric_bbox_values() -> None:
    locator = locator_from_location({"page": 1, "bbox": ["a", 2]})

    assert locator.quality == "page"
    assert locator.bbox is None


def test_citation_locator_serializes_without_object_keys() -> None:
    citation = Citation(
        id="citation-1",
        evidence_ids=(uuid4(),),
        source_file_id=uuid4(),
        quote="quote",
        locator=CitationLocator("page", page=2, bbox=(0.0, 0.0, 100.0, 20.0)),
    )

    payload = search_response_to_wire(SearchResponse(
        "query",
        (),
        (citation,),
        (),
        SearchMeta("request", SearchRoute.FAST, 1, (), ()),
    ))

    locator = payload["citations"][0]["locator"]
    assert locator["quality"] == "page"
    assert locator["bbox"] == [0.0, 0.0, 100.0, 20.0]
    assert "object_key" not in json.dumps(payload)
