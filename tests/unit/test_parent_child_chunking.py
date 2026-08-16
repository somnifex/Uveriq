from uuid import uuid4

import pytest

from pi_rag.chunking import (
    CanonicalNodeInput,
    InvalidChunkingConfigurationError,
    ParentChildChunker,
    ProjectionInput,
    configuration_sha256,
)
from pi_rag.domain import ChunkingStrategy


def make_source(configuration: dict[str, object]) -> ProjectionInput:
    nodes = (
        CanonicalNodeInput(uuid4(), 0, "one two three four"),
        CanonicalNodeInput(uuid4(), 1, "five six seven eight"),
    )
    return ProjectionInput(
        uuid4(),
        uuid4(),
        ChunkingStrategy.PARENT_CHILD,
        configuration,
        configuration_sha256(configuration),
        nodes,
    )


def test_parent_child_hierarchy_has_deterministic_overlapping_children() -> None:
    source = make_source(
        {"parent_max_tokens": 5, "child_max_tokens": 3, "child_overlap_tokens": 1}
    )
    draft = ParentChildChunker().build(source)
    parents = [chunk for chunk in draft.chunks if chunk.kind == "parent"]
    children = [chunk for chunk in draft.chunks if chunk.kind == "child"]

    assert [chunk.token_count for chunk in parents] == [5, 3]
    assert [chunk.token_count for chunk in children] == [3, 3, 3]
    assert [chunk.parent_ordinal for chunk in children] == [0, 0, 1]
    assert children[0].content == "one two three"
    assert children[1].content == "three four\nfive"
    assert children[2].content == "six seven eight"
    node_content = {node.id: node.content for node in source.nodes}
    for chunk in draft.chunks:
        assert chunk.content == "\n".join(
            node_content[span.document_node_id][span.start_char : span.end_char]
            for span in chunk.spans
        )


@pytest.mark.parametrize(
    "configuration",
    [
        {"parent_max_tokens": 4, "child_max_tokens": 5},
        {"parent_max_tokens": 4, "child_max_tokens": 2, "child_overlap_tokens": 2},
        {"parent_max_tokens": 0, "child_max_tokens": 1},
        {"parent_max_tokens": 4, "child_max_tokens": True},
    ],
)
def test_parent_child_rejects_invalid_budgets(configuration: dict[str, object]) -> None:
    with pytest.raises(InvalidChunkingConfigurationError):
        ParentChildChunker().build(make_source(configuration))
