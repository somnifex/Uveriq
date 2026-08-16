from datetime import UTC, datetime
from uuid import uuid4

import pytest

from uveriq.domain import (
    Chunk,
    ChunkSpan,
    ChunkingStrategy,
    Evidence,
    EvidenceSpan,
    IngestionProfile,
)

NOW = datetime(2026, 8, 15, tzinfo=UTC)
HASH = "b" * 64


def test_ingestion_profile_keeps_versioned_strategy_and_configuration_identity() -> None:
    profile = IngestionProfile(
        id=uuid4(),
        knowledge_base_id=uuid4(),
        name="default",
        version=1,
        strategy=ChunkingStrategy.STRUCTURE_AWARE,
        configuration={"max_tokens": 512},
        configuration_sha256=HASH,
        created_at=NOW,
    )

    assert profile.strategy == "structure-aware"
    assert profile.configuration_sha256 == HASH


def test_chunk_and_evidence_remain_distinct_domain_types() -> None:
    chunk = Chunk(
        id=uuid4(),
        chunk_projection_id=uuid4(),
        ordinal=0,
        content="retrieval unit",
        token_count=2,
        created_at=NOW,
    )
    evidence = Evidence(
        id=uuid4(),
        canonical_document_id=uuid4(),
        evidence_key_sha256="c" * 64,
        text="factual support",
        content_sha256="d" * 64,
        created_at=NOW,
    )

    assert type(chunk) is not type(evidence)
    assert chunk.content != evidence.text


@pytest.mark.parametrize(("start_char", "end_char"), [(-1, 1), (0, 0), (2, 1)])
def test_chunk_span_rejects_invalid_half_open_range(start_char: int, end_char: int) -> None:
    with pytest.raises(ValueError, match="half-open"):
        ChunkSpan(
            id=uuid4(),
            chunk_id=uuid4(),
            document_node_id=uuid4(),
            ordinal=0,
            start_char=start_char,
            end_char=end_char,
        )


def test_evidence_span_keeps_source_location() -> None:
    span = EvidenceSpan(
        id=uuid4(),
        evidence_id=uuid4(),
        document_node_id=uuid4(),
        ordinal=0,
        start_char=4,
        end_char=12,
        source_location={"page": 3, "bbox": [1, 2, 3, 4]},
    )

    assert span.source_location["page"] == 3


def test_chunk_requires_positive_token_count() -> None:
    with pytest.raises(ValueError, match="token_count"):
        Chunk(
            id=uuid4(),
            chunk_projection_id=uuid4(),
            ordinal=0,
            content="content",
            token_count=0,
            created_at=NOW,
        )
