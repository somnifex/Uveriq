from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol


class ProviderErrorKind(StrEnum):
    AUTHORIZATION = "authorization"
    INVALID_REQUEST = "invalid_request"
    RATE_LIMITED = "rate_limited"
    TEMPORARY = "temporary"
    UNAVAILABLE = "unavailable"


class ProviderError(RuntimeError):
    def __init__(self, kind: ProviderErrorKind, safe_message: str) -> None:
        super().__init__(safe_message)
        self.kind = kind

    @property
    def retryable(self) -> bool:
        return self.kind in {
            ProviderErrorKind.RATE_LIMITED,
            ProviderErrorKind.TEMPORARY,
            ProviderErrorKind.UNAVAILABLE,
        }


@dataclass(frozen=True, slots=True)
class EmbeddingRequest:
    texts: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EmbeddingResult:
    vectors: tuple[tuple[float, ...], ...]
    model: str


@dataclass(frozen=True, slots=True)
class RerankCandidate:
    id: str
    text: str


@dataclass(frozen=True, slots=True)
class RerankRequest:
    query: str
    candidates: tuple[RerankCandidate, ...]
    limit: int


@dataclass(frozen=True, slots=True)
class RerankResult:
    candidate_id: str
    score: float


@dataclass(frozen=True, slots=True)
class LLMRequest:
    system: str
    user: str
    max_output_tokens: int


@dataclass(frozen=True, slots=True)
class LLMResult:
    text: str
    model: str
    input_tokens: int
    output_tokens: int


@dataclass(frozen=True, slots=True)
class VisionRequest:
    content: bytes
    media_type: str
    instruction: str
    max_output_tokens: int


@dataclass(frozen=True, slots=True)
class VisionResult:
    text: str
    model: str


class EmbeddingProvider(Protocol):
    async def embed(self, request: EmbeddingRequest) -> EmbeddingResult: ...


class RerankProvider(Protocol):
    async def rerank(self, request: RerankRequest) -> Sequence[RerankResult]: ...


class LLMProvider(Protocol):
    async def complete(self, request: LLMRequest) -> LLMResult: ...


class VisionProvider(Protocol):
    async def describe(self, request: VisionRequest) -> VisionResult: ...
