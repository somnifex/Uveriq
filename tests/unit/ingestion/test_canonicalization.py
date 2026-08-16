from hashlib import sha256
from uuid import UUID, uuid4

import pytest

from uveriq.ingestion import (
    CanonicalDraft,
    CanonicalizationResult,
    CanonicalizationService,
    InvalidSourceContentError,
    MarkdownParser,
    ParserRegistry,
    PlainTextParser,
    UnsupportedMediaTypeError,
)
from uveriq.ingestion.canonicalization import SourceForCanonicalization
from uveriq.storage import ImmutableObjectConflictError


def test_plain_text_parser_preserves_paragraph_line_ranges() -> None:
    draft = PlainTextParser().parse(b"First line\ncontinues\n\nSecond paragraph\n")

    assert [node.kind for node in draft.nodes] == ["paragraph", "paragraph"]
    assert draft.nodes[0].content == "First line\ncontinues"
    assert draft.nodes[0].source_location == {"line_start": 1, "line_end": 2}
    assert draft.nodes[1].source_location == {"line_start": 4, "line_end": 4}


def test_markdown_parser_emits_heading_paragraph_and_code_nodes() -> None:
    draft = MarkdownParser().parse(
        b"# Heading\n\nParagraph text\n\n```python\nprint('ok')\n```\n"
    )

    assert [node.kind for node in draft.nodes] == ["heading", "paragraph", "code"]
    assert draft.nodes[0].source_location["level"] == 1
    assert draft.nodes[2].content == "print('ok')"


@pytest.mark.parametrize("content", [b"\xff", b" \n\n"])
def test_text_parser_rejects_invalid_or_empty_utf8(content: bytes) -> None:
    with pytest.raises(InvalidSourceContentError):
        PlainTextParser().parse(content)


def test_markdown_parser_rejects_unclosed_code_fence() -> None:
    with pytest.raises(InvalidSourceContentError, match="fence"):
        MarkdownParser().parse(b"```\nnot closed")


class MemoryObjectStore:
    def __init__(self, content: bytes) -> None:
        self.content = content

    def put_immutable(self, **_values: object) -> bool:
        raise AssertionError("canonicalization must not write source objects")

    def get_immutable(self, *, key: str, checksum_sha256: str) -> bytes:
        if sha256(self.content).hexdigest() != checksum_sha256:
            raise ImmutableObjectConflictError("checksum mismatch")
        return self.content


class MemoryCanonicalRepository:
    def __init__(self, tenant_id: UUID, source: SourceForCanonicalization) -> None:
        self.tenant_id = tenant_id
        self.source = source
        self.draft: CanonicalDraft | None = None
        self.canonical_id = uuid4()

    def load_source(self, *, tenant_id: UUID, source_file_id: UUID) -> SourceForCanonicalization:
        if tenant_id != self.tenant_id or source_file_id != self.source.source_file_id:
            raise AssertionError("unauthorized source")
        return self.source

    def persist(self, source: SourceForCanonicalization, draft: CanonicalDraft) -> CanonicalizationResult:
        if self.draft is None:
            self.draft = draft
            return CanonicalizationResult(self.canonical_id, len(draft.nodes), created=True)
        assert self.draft == draft
        return CanonicalizationResult(self.canonical_id, len(draft.nodes), created=False)


def test_canonicalization_retry_reuses_deterministic_draft() -> None:
    tenant_id = uuid4()
    content = b"One paragraph"
    source = SourceForCanonicalization(
        source_file_id=uuid4(),
        document_version_id=uuid4(),
        object_key="sources/object",
        media_type="text/plain; charset=utf-8",
        checksum_sha256=sha256(content).hexdigest(),
    )
    repository = MemoryCanonicalRepository(tenant_id, source)
    service = CanonicalizationService(
        MemoryObjectStore(content),
        repository,
        ParserRegistry((PlainTextParser(), MarkdownParser())),
    )

    first = service.canonicalize(tenant_id=tenant_id, source_file_id=source.source_file_id)
    retry = service.canonicalize(tenant_id=tenant_id, source_file_id=source.source_file_id)

    assert first.created is True
    assert retry.created is False
    assert first.canonical_document_id == retry.canonical_document_id
    assert first.node_count == 1


def test_registry_rejects_unsupported_media_type() -> None:
    with pytest.raises(UnsupportedMediaTypeError):
        ParserRegistry((PlainTextParser(),)).select("application/pdf")
