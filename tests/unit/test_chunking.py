from uuid import UUID

import pytest

from pi_rag.chunking import (
    CanonicalNodeInput,
    FixedTokenChunker,
    InvalidChunkingConfigurationError,
    ProjectionInput,
    ProjectionIntegrityError,
    configuration_sha256,
)
from pi_rag.domain import ChunkingStrategy

CANONICAL_ID = UUID("00000000-0000-0000-0000-000000000601")
PROFILE_ID = UUID("00000000-0000-0000-0000-000000000602")
NODE_ONE = UUID("00000000-0000-0000-0000-000000000603")
NODE_TWO = UUID("00000000-0000-0000-0000-000000000604")


def source(configuration: dict[str, object]) -> ProjectionInput:
    return ProjectionInput(
        canonical_document_id=CANONICAL_ID,
        ingestion_profile_id=PROFILE_ID,
        strategy=ChunkingStrategy.FIXED_TOKEN,
        configuration=configuration,
        configuration_sha256=configuration_sha256(configuration),
        nodes=(
            CanonicalNodeInput(NODE_ONE, 0, "alpha beta gamma"),
            CanonicalNodeInput(NODE_TWO, 1, "delta epsilon"),
        ),
    )


def test_fixed_token_chunks_overlap_and_reconstruct_from_exact_spans() -> None:
    projection_source = source({"max_tokens": 3, "overlap_tokens": 1})
    draft = FixedTokenChunker().build(projection_source)

    assert [chunk.token_count for chunk in draft.chunks] == [3, 3]
    assert [chunk.content for chunk in draft.chunks] == [
        "alpha beta gamma",
        "gamma\ndelta epsilon",
    ]
    assert [(span.document_node_id, span.start_char, span.end_char) for span in draft.chunks[1].spans] == [
        (NODE_ONE, 11, 16),
        (NODE_TWO, 0, 13),
    ]

    content_by_node = {node.id: node.content for node in projection_source.nodes}
    for chunk in draft.chunks:
        reconstructed = "\n".join(
            content_by_node[span.document_node_id][span.start_char : span.end_char]
            for span in chunk.spans
        )
        assert reconstructed == chunk.content


@pytest.mark.parametrize(
    "configuration",
    [
        {},
        {"max_tokens": 0},
        {"max_tokens": 2, "overlap_tokens": -1},
        {"max_tokens": 2, "overlap_tokens": 2},
        {"max_tokens": True},
    ],
)
def test_fixed_token_rejects_invalid_budgets(configuration: dict[str, object]) -> None:
    with pytest.raises(InvalidChunkingConfigurationError):
        FixedTokenChunker().build(source(configuration))


def test_fixed_token_rejects_configuration_hash_mismatch() -> None:
    projection_source = source({"max_tokens": 2})
    projection_source = ProjectionInput(
        canonical_document_id=projection_source.canonical_document_id,
        ingestion_profile_id=projection_source.ingestion_profile_id,
        strategy=projection_source.strategy,
        configuration=projection_source.configuration,
        configuration_sha256="f" * 64,
        nodes=projection_source.nodes,
    )

    with pytest.raises(ProjectionIntegrityError, match="hash"):
        FixedTokenChunker().build(projection_source)


def test_fixed_token_rejects_empty_canonical_text() -> None:
    configuration = {"max_tokens": 2}
    projection_source = ProjectionInput(
        CANONICAL_ID,
        PROFILE_ID,
        ChunkingStrategy.FIXED_TOKEN,
        configuration,
        configuration_sha256(configuration),
        (CanonicalNodeInput(NODE_ONE, 0, "   \n"),),
    )

    with pytest.raises(ProjectionIntegrityError, match="tokens"):
        FixedTokenChunker().build(projection_source)
