from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from pi_rag.storage import ObjectStore


class CanonicalizationError(RuntimeError):
    pass


class UnsupportedMediaTypeError(CanonicalizationError):
    pass


class InvalidSourceContentError(CanonicalizationError):
    pass


@dataclass(frozen=True, slots=True)
class SourceForCanonicalization:
    source_file_id: UUID
    document_version_id: UUID
    object_key: str
    media_type: str
    checksum_sha256: str


@dataclass(frozen=True, slots=True)
class CanonicalNodeDraft:
    kind: str
    content: str
    source_location: Mapping[str, object]


@dataclass(frozen=True, slots=True)
class CanonicalDraft:
    canonical_format: str
    schema_version: str
    parser_name: str
    parser_version: str
    nodes: tuple[CanonicalNodeDraft, ...]


@dataclass(frozen=True, slots=True)
class CanonicalizationResult:
    canonical_document_id: UUID
    node_count: int
    created: bool


class CanonicalParser(Protocol):
    media_types: Sequence[str]
    name: str
    version: str

    def parse(self, content: bytes) -> CanonicalDraft: ...


class CanonicalRepository(Protocol):
    def load_source(self, *, tenant_id: UUID, source_file_id: UUID) -> SourceForCanonicalization: ...

    def persist(self, source: SourceForCanonicalization, draft: CanonicalDraft) -> CanonicalizationResult: ...


def decode_utf8(content: bytes) -> list[str]:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise InvalidSourceContentError("Source is not valid UTF-8.") from None
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not any(line.strip() for line in lines):
        raise InvalidSourceContentError("Source contains no text.")
    return lines


def paragraph_nodes(lines: Sequence[str]) -> tuple[CanonicalNodeDraft, ...]:
    nodes: list[CanonicalNodeDraft] = []
    start = 0
    buffer: list[str] = []
    for index, line in enumerate((*lines, ""), start=1):
        if line.strip():
            if not buffer:
                start = index
            buffer.append(line.strip())
            continue
        if buffer:
            nodes.append(
                CanonicalNodeDraft(
                    kind="paragraph",
                    content="\n".join(buffer),
                    source_location={"line_start": start, "line_end": index - 1},
                )
            )
            buffer = []
    return tuple(nodes)


class PlainTextParser:
    media_types = ("text/plain",)
    name = "pi-text"
    version = "1"

    def parse(self, content: bytes) -> CanonicalDraft:
        nodes = paragraph_nodes(decode_utf8(content))
        return CanonicalDraft("pi-canonical", "1", self.name, self.version, nodes)


class MarkdownParser:
    media_types = ("text/markdown", "text/x-markdown")
    name = "pi-markdown"
    version = "1"

    def parse(self, content: bytes) -> CanonicalDraft:
        lines = decode_utf8(content)
        nodes: list[CanonicalNodeDraft] = []
        paragraph: list[str] = []
        paragraph_start = 0
        code: list[str] | None = None
        code_start = 0

        def flush_paragraph(line_end: int) -> None:
            nonlocal paragraph
            if paragraph:
                nodes.append(
                    CanonicalNodeDraft(
                        kind="paragraph",
                        content="\n".join(paragraph),
                        source_location={"line_start": paragraph_start, "line_end": line_end},
                    )
                )
                paragraph = []

        for line_number, line in enumerate(lines, start=1):
            if line.startswith("```"):
                if code is None:
                    flush_paragraph(line_number - 1)
                    code = []
                    code_start = line_number
                else:
                    if code:
                        nodes.append(
                            CanonicalNodeDraft(
                                kind="code",
                                content="\n".join(code),
                                source_location={"line_start": code_start, "line_end": line_number},
                            )
                        )
                    code = None
                continue
            if code is not None:
                code.append(line)
                continue
            heading = re.match(r"^(#{1,6})\s+(.+?)\s*$", line)
            if heading:
                flush_paragraph(line_number - 1)
                nodes.append(
                    CanonicalNodeDraft(
                        kind="heading",
                        content=heading.group(2),
                        source_location={"line_start": line_number, "line_end": line_number, "level": len(heading.group(1))},
                    )
                )
            elif line.strip():
                if not paragraph:
                    paragraph_start = line_number
                paragraph.append(line.strip())
            else:
                flush_paragraph(line_number - 1)

        if code is not None:
            raise InvalidSourceContentError("Markdown code fence is not closed.")
        flush_paragraph(len(lines))
        if not nodes:
            raise InvalidSourceContentError("Source contains no canonical nodes.")
        return CanonicalDraft("pi-canonical", "1", self.name, self.version, tuple(nodes))


class ParserRegistry:
    def __init__(self, parsers: Sequence[CanonicalParser]) -> None:
        self._parsers = {media_type: parser for parser in parsers for media_type in parser.media_types}

    def select(self, media_type: str) -> CanonicalParser:
        normalized = media_type.partition(";")[0].strip().lower()
        parser = self._parsers.get(normalized)
        if parser is None:
            raise UnsupportedMediaTypeError("Source media type is not supported.")
        return parser


class CanonicalizationService:
    def __init__(
        self,
        object_store: ObjectStore,
        repository: CanonicalRepository,
        parser_registry: ParserRegistry,
    ) -> None:
        self._object_store = object_store
        self._repository = repository
        self._parser_registry = parser_registry

    def canonicalize(self, *, tenant_id: UUID, source_file_id: UUID) -> CanonicalizationResult:
        source = self._repository.load_source(tenant_id=tenant_id, source_file_id=source_file_id)
        parser = self._parser_registry.select(source.media_type)
        content = self._object_store.get_immutable(
            key=source.object_key,
            checksum_sha256=source.checksum_sha256,
        )
        draft = parser.parse(content)
        return self._repository.persist(source, draft)
