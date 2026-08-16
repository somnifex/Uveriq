from datetime import UTC, datetime
from uuid import UUID, uuid4

from pi_rag.chunking import (
    CanonicalNodeInput,
    ProjectionInput,
    StructureAwareChunker,
    configuration_sha256,
)
from pi_rag.domain import ChunkingStrategy
from pi_rag.profiles import ProfileResult, ProfileService, ProfileSpec

TENANT_ID = UUID("10000000-0000-0000-0000-000000000701")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-0000-0000-000000000701")


def test_structure_chunker_keeps_fitting_nodes_and_splits_only_oversized_node() -> None:
    configuration = {"max_tokens": 4}
    nodes = (
        CanonicalNodeInput(uuid4(), 0, "heading one"),
        CanonicalNodeInput(uuid4(), 1, "short paragraph"),
        CanonicalNodeInput(uuid4(), 2, "one two three four five six"),
    )
    source = ProjectionInput(
        uuid4(),
        uuid4(),
        ChunkingStrategy.STRUCTURE_AWARE,
        configuration,
        configuration_sha256(configuration),
        nodes,
    )

    draft = StructureAwareChunker().build(source)

    assert [chunk.content for chunk in draft.chunks] == [
        "heading one\nshort paragraph",
        "one two three four",
        "five six",
    ]
    assert [chunk.token_count for chunk in draft.chunks] == [4, 4, 2]
    assert [len(chunk.spans) for chunk in draft.chunks] == [2, 1, 1]
    assert draft.chunks[1].spans[0].start_char == 0
    assert draft.chunks[1].spans[0].end_char == len("one two three four")
    assert draft.chunks[2].spans[0].start_char == len("one two three four ")


class FakeProfileRepository:
    def __init__(self) -> None:
        self.by_hash: dict[str, ProfileResult] = {}

    def create(self, spec: ProfileSpec, configuration_hash: str) -> ProfileResult:
        if configuration_hash in self.by_hash:
            existing = self.by_hash[configuration_hash]
            return ProfileResult(
                existing.id,
                existing.version,
                existing.configuration_sha256,
                existing.created_at,
                False,
            )
        result = ProfileResult(
            uuid4(),
            len(self.by_hash) + 1,
            configuration_hash,
            datetime.now(UTC),
            True,
        )
        self.by_hash[configuration_hash] = result
        return result


def test_profile_service_uses_canonical_configuration_identity() -> None:
    repository = FakeProfileRepository()
    service = ProfileService(repository)

    first = service.create(
        ProfileSpec(
            TENANT_ID,
            KNOWLEDGE_BASE_ID,
            "default",
            ChunkingStrategy.STRUCTURE_AWARE,
            {"max_tokens": 4, "mode": "safe"},
        )
    )
    retry = service.create(
        ProfileSpec(
            TENANT_ID,
            KNOWLEDGE_BASE_ID,
            "default",
            ChunkingStrategy.STRUCTURE_AWARE,
            {"mode": "safe", "max_tokens": 4},
        )
    )

    assert first.id == retry.id
    assert first.created is True
    assert retry.created is False
