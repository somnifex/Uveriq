from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from pi_rag.domain import ChunkingStrategy


class ChunkingError(RuntimeError):
    pass


class InvalidChunkingConfigurationError(ChunkingError):
    pass


class ProjectionIntegrityError(ChunkingError):
    pass


@dataclass(frozen=True, slots=True)
class CanonicalNodeInput:
    id: UUID
    ordinal: int
    content: str


@dataclass(frozen=True, slots=True)
class ProjectionInput:
    canonical_document_id: UUID
    ingestion_profile_id: UUID
    strategy: ChunkingStrategy
    configuration: dict[str, object]
    configuration_sha256: str
    nodes: tuple[CanonicalNodeInput, ...]


@dataclass(frozen=True, slots=True)
class ChunkSpanDraft:
    document_node_id: UUID
    start_char: int
    end_char: int


@dataclass(frozen=True, slots=True)
class ChunkDraft:
    content: str
    token_count: int
    spans: tuple[ChunkSpanDraft, ...]
    kind: str = "leaf"
    parent_ordinal: int | None = None


@dataclass(frozen=True, slots=True)
class ProjectionDraft:
    chunker_name: str
    chunker_version: str
    configuration_sha256: str
    chunks: tuple[ChunkDraft, ...]


@dataclass(frozen=True, slots=True)
class ProjectionResult:
    projection_id: UUID
    chunk_count: int
    created: bool


class ProjectionRepository(Protocol):
    def load(
        self,
        *,
        tenant_id: UUID,
        canonical_document_id: UUID,
        ingestion_profile_id: UUID,
    ) -> ProjectionInput: ...

    def persist(self, source: ProjectionInput, draft: ProjectionDraft) -> ProjectionResult: ...


def configuration_sha256(configuration: dict[str, object]) -> str:
    payload = json.dumps(
        configuration,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


class FixedTokenChunker:
    name = "pi-fixed-whitespace-token"
    version = "1"
    _tokens = re.compile(r"\S+")

    def build(self, source: ProjectionInput) -> ProjectionDraft:
        if source.strategy != ChunkingStrategy.FIXED_TOKEN:
            raise InvalidChunkingConfigurationError("Profile is not fixed-token.")
        if configuration_sha256(source.configuration) != source.configuration_sha256:
            raise ProjectionIntegrityError("Profile configuration hash does not match its content.")
        max_tokens = source.configuration.get("max_tokens")
        overlap_tokens = source.configuration.get("overlap_tokens", 0)
        if (
            not isinstance(max_tokens, int)
            or isinstance(max_tokens, bool)
            or max_tokens < 1
            or not isinstance(overlap_tokens, int)
            or isinstance(overlap_tokens, bool)
            or overlap_tokens < 0
            or overlap_tokens >= max_tokens
        ):
            raise InvalidChunkingConfigurationError(
                "max_tokens must be positive and overlap_tokens must be smaller."
            )

        tokens: list[tuple[CanonicalNodeInput, int, int]] = []
        for node in source.nodes:
            tokens.extend((node, match.start(), match.end()) for match in self._tokens.finditer(node.content))
        if not tokens:
            raise ProjectionIntegrityError("Canonical document contains no chunkable tokens.")

        chunks: list[ChunkDraft] = []
        step = max_tokens - overlap_tokens
        for start in range(0, len(tokens), step):
            window = tokens[start : start + max_tokens]
            if not window:
                break
            spans: list[ChunkSpanDraft] = []
            for node, token_start, token_end in window:
                if spans and spans[-1].document_node_id == node.id:
                    previous = spans[-1]
                    spans[-1] = ChunkSpanDraft(node.id, previous.start_char, token_end)
                else:
                    spans.append(ChunkSpanDraft(node.id, token_start, token_end))
            node_content = {node.id: node.content for node in source.nodes}
            content = "\n".join(
                node_content[span.document_node_id][span.start_char : span.end_char]
                for span in spans
            )
            chunks.append(ChunkDraft(content, len(window), tuple(spans)))
            if start + max_tokens >= len(tokens):
                break
        return ProjectionDraft(
            chunker_name=self.name,
            chunker_version=self.version,
            configuration_sha256=source.configuration_sha256,
            chunks=tuple(chunks),
        )


class StructureAwareChunker:
    name = "pi-structure-aware"
    version = "1"
    _tokens = re.compile(r"\S+")

    def build(self, source: ProjectionInput) -> ProjectionDraft:
        if source.strategy != ChunkingStrategy.STRUCTURE_AWARE:
            raise InvalidChunkingConfigurationError("Profile is not structure-aware.")
        if configuration_sha256(source.configuration) != source.configuration_sha256:
            raise ProjectionIntegrityError("Profile configuration hash does not match its content.")
        max_tokens = source.configuration.get("max_tokens")
        if not isinstance(max_tokens, int) or isinstance(max_tokens, bool) or max_tokens < 1:
            raise InvalidChunkingConfigurationError("max_tokens must be positive.")

        chunks: list[ChunkDraft] = []
        pending: list[tuple[CanonicalNodeInput, int, int, int]] = []
        pending_tokens = 0

        def flush() -> None:
            nonlocal pending, pending_tokens
            if not pending:
                return
            chunks.append(
                ChunkDraft(
                    "\n".join(node.content[start:end] for node, start, end, _ in pending),
                    pending_tokens,
                    tuple(ChunkSpanDraft(node.id, start, end) for node, start, end, _ in pending),
                )
            )
            pending = []
            pending_tokens = 0

        for node in source.nodes:
            matches = list(self._tokens.finditer(node.content))
            if not matches:
                continue
            if len(matches) > max_tokens:
                flush()
                for start in range(0, len(matches), max_tokens):
                    window = matches[start : start + max_tokens]
                    char_start, char_end = window[0].start(), window[-1].end()
                    chunks.append(
                        ChunkDraft(
                            node.content[char_start:char_end],
                            len(window),
                            (ChunkSpanDraft(node.id, char_start, char_end),),
                        )
                    )
                continue
            if pending_tokens + len(matches) > max_tokens:
                flush()
            pending.append((node, matches[0].start(), matches[-1].end(), len(matches)))
            pending_tokens += len(matches)
        flush()
        if not chunks:
            raise ProjectionIntegrityError("Canonical document contains no chunkable tokens.")
        return ProjectionDraft(
            self.name,
            self.version,
            source.configuration_sha256,
            tuple(chunks),
        )


class ParentChildChunker:
    name = "pi-parent-child"
    version = "1"
    _tokens = re.compile(r"\S+")

    @staticmethod
    def _draft(
        tokens: list[tuple[CanonicalNodeInput, int, int]],
        *,
        kind: str,
        parent_ordinal: int | None = None,
    ) -> ChunkDraft:
        spans: list[ChunkSpanDraft] = []
        for node, start, end in tokens:
            if spans and spans[-1].document_node_id == node.id:
                previous = spans[-1]
                spans[-1] = ChunkSpanDraft(node.id, previous.start_char, end)
            else:
                spans.append(ChunkSpanDraft(node.id, start, end))
        content_by_node = {node.id: node.content for node, _, _ in tokens}
        content = "\n".join(
            content_by_node[span.document_node_id][span.start_char : span.end_char]
            for span in spans
        )
        return ChunkDraft(content, len(tokens), tuple(spans), kind, parent_ordinal)

    def build(self, source: ProjectionInput) -> ProjectionDraft:
        if source.strategy != ChunkingStrategy.PARENT_CHILD:
            raise InvalidChunkingConfigurationError("Profile is not parent-child.")
        if configuration_sha256(source.configuration) != source.configuration_sha256:
            raise ProjectionIntegrityError("Profile configuration hash does not match its content.")
        parent_max = source.configuration.get("parent_max_tokens")
        child_max = source.configuration.get("child_max_tokens")
        overlap = source.configuration.get("child_overlap_tokens", 0)
        values = (parent_max, child_max, overlap)
        if any(not isinstance(value, int) or isinstance(value, bool) for value in values):
            raise InvalidChunkingConfigurationError("Parent-child budgets must be integers.")
        assert isinstance(parent_max, int) and isinstance(child_max, int) and isinstance(overlap, int)
        if parent_max < 1 or child_max < 1 or child_max > parent_max or overlap < 0 or overlap >= child_max:
            raise InvalidChunkingConfigurationError("Parent-child token budgets are invalid.")

        tokens: list[tuple[CanonicalNodeInput, int, int]] = []
        for node in source.nodes:
            tokens.extend((node, match.start(), match.end()) for match in self._tokens.finditer(node.content))
        if not tokens:
            raise ProjectionIntegrityError("Canonical document contains no chunkable tokens.")
        parent_windows = [tokens[start : start + parent_max] for start in range(0, len(tokens), parent_max)]
        parents = [self._draft(window, kind="parent") for window in parent_windows]
        children: list[ChunkDraft] = []
        child_step = child_max - overlap
        for parent_ordinal, parent_tokens in enumerate(parent_windows):
            for start in range(0, len(parent_tokens), child_step):
                window = parent_tokens[start : start + child_max]
                children.append(
                    self._draft(window, kind="child", parent_ordinal=parent_ordinal)
                )
                if start + child_max >= len(parent_tokens):
                    break
        return ProjectionDraft(
            self.name,
            self.version,
            source.configuration_sha256,
            tuple((*parents, *children)),
        )


class Chunker(Protocol):
    def build(self, source: ProjectionInput) -> ProjectionDraft: ...


class ProjectionService:
    def __init__(self, repository: ProjectionRepository, chunker: Chunker) -> None:
        self._repository = repository
        self._chunker = chunker

    def project(
        self,
        *,
        tenant_id: UUID,
        canonical_document_id: UUID,
        ingestion_profile_id: UUID,
    ) -> ProjectionResult:
        source = self._repository.load(
            tenant_id=tenant_id,
            canonical_document_id=canonical_document_id,
            ingestion_profile_id=ingestion_profile_id,
        )
        return self._repository.persist(source, self._chunker.build(source))
