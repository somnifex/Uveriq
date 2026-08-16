from __future__ import annotations

import json
import math
from collections.abc import Sequence
from typing import Protocol
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from uveriq.providers.contracts import (
    EmbeddingRequest,
    EmbeddingResult,
    LLMRequest,
    LLMResult,
    ProviderError,
    ProviderErrorKind,
    RerankCandidate,
    RerankRequest,
    RerankResult,
)


class ProviderHttpTransport(Protocol):
    def request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
    ) -> tuple[int, bytes]: ...


class UrllibProviderTransport:
    def __init__(self, *, timeout: float = 30.0) -> None:
        self._timeout = timeout

    def request(
        self,
        method: str,
        url: str,
        headers: dict[str, str],
        body: bytes | None,
    ) -> tuple[int, bytes]:
        request = Request(url, data=body, method=method)
        for key, value in headers.items():
            request.add_header(key, value)
        try:
            with urlopen(request, timeout=self._timeout) as response:
                return response.status, response.read()
        except HTTPError as error:
            return error.code, error.read()
        except Exception:
            raise ProviderError(
                ProviderErrorKind.UNAVAILABLE,
                "provider is unreachable",
            ) from None


def _status_error(status: int, operation: str) -> ProviderError:
    if status in (401, 403):
        return ProviderError(
            ProviderErrorKind.AUTHORIZATION,
            f"{operation} provider rejected the credentials",
        )
    if status == 429:
        return ProviderError(
            ProviderErrorKind.RATE_LIMITED,
            f"{operation} provider is rate limited",
        )
    if status in (400, 404, 422):
        return ProviderError(
            ProviderErrorKind.INVALID_REQUEST,
            f"{operation} request was rejected",
        )
    return ProviderError(
        ProviderErrorKind.UNAVAILABLE,
        f"{operation} provider is unavailable",
    )


def _invalid_response(operation: str) -> ProviderError:
    return ProviderError(
        ProviderErrorKind.TEMPORARY,
        f"{operation} provider returned an invalid response",
    )


class HttpEmbeddingProvider:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        dimensions: int,
        transport: ProviderHttpTransport | None = None,
        *,
        max_items: int = 96,
        max_bytes: int = 128_000,
    ) -> None:
        if not base_url.strip() or not model.strip() or dimensions < 1:
            raise ValueError("Embedding provider configuration is invalid")
        if max_items < 1 or max_bytes < 1:
            raise ValueError("Embedding batching ceilings must be positive")
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._dimensions = dimensions
        self._transport = transport or UrllibProviderTransport()
        self._max_items = max_items
        self._max_bytes = max_bytes

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

    def _batches(self, texts: tuple[str, ...]) -> Sequence[tuple[str, ...]]:
        batches: list[tuple[str, ...]] = []
        current: list[str] = []
        current_bytes = 0
        for text in texts:
            size = len(text.encode("utf-8"))
            if current and (
                len(current) >= self._max_items or current_bytes + size > self._max_bytes
            ):
                batches.append(tuple(current))
                current = []
                current_bytes = 0
            current.append(text)
            current_bytes += size
        if current:
            batches.append(tuple(current))
        return batches

    async def embed(self, request: EmbeddingRequest) -> EmbeddingResult:
        if not request.texts:
            return EmbeddingResult((), self._model)
        vectors: list[tuple[float, ...]] = []
        for batch in self._batches(request.texts):
            status, body = self._transport.request(
                "POST",
                f"{self._base_url}/embeddings",
                self._headers(),
                json.dumps({"model": self._model, "input": list(batch)}).encode("utf-8"),
            )
            if status not in (200, 201):
                raise _status_error(status, "embedding")
            vectors.extend(self._parse(batch, body))
        return EmbeddingResult(tuple(vectors), self._model)

    def _parse(
        self,
        batch: tuple[str, ...],
        body: bytes,
    ) -> list[tuple[float, ...]]:
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise _invalid_response("embedding") from None
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, list) or len(data) != len(batch):
            raise _invalid_response("embedding")
        by_index: dict[int, tuple[float, ...]] = {}
        for item in data:
            if not isinstance(item, dict):
                raise _invalid_response("embedding")
            index = item.get("index")
            embedding = item.get("embedding")
            if not isinstance(index, int) or index in by_index or not isinstance(embedding, list):
                raise _invalid_response("embedding")
            try:
                vector = tuple(float(value) for value in embedding)
            except (TypeError, ValueError):
                raise _invalid_response("embedding") from None
            if len(vector) != self._dimensions:
                raise _invalid_response("embedding")
            if any(not math.isfinite(value) for value in vector):
                raise _invalid_response("embedding")
            by_index[index] = vector
        if sorted(by_index) != list(range(len(batch))):
            raise _invalid_response("embedding")
        return [by_index[index] for index in range(len(batch))]


class HttpRerankProvider:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        transport: ProviderHttpTransport | None = None,
    ) -> None:
        if not base_url.strip() or not model.strip():
            raise ValueError("Rerank provider configuration is invalid")
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._transport = transport or UrllibProviderTransport()

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

    async def rerank(self, request: RerankRequest) -> Sequence[RerankResult]:
        if not request.candidates:
            return ()
        documents = [{"id": item.id, "text": item.text} for item in request.candidates]
        status, body = self._transport.request(
            "POST",
            f"{self._base_url}/rerank",
            self._headers(),
            json.dumps(
                {
                    "model": self._model,
                    "query": request.query,
                    "documents": documents,
                    "top_n": request.limit,
                }
            ).encode("utf-8"),
        )
        if status not in (200, 201):
            raise _status_error(status, "rerank")
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise _invalid_response("rerank") from None
        results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(results, list):
            raise _invalid_response("rerank")
        by_index: dict[int, float] = {}
        for item in results:
            if not isinstance(item, dict):
                raise _invalid_response("rerank")
            index = item.get("index")
            score = item.get("relevance_score")
            if not isinstance(index, int) or index < 0 or index >= len(request.candidates):
                raise _invalid_response("rerank")
            if index in by_index or not isinstance(score, (int, float)):
                raise _invalid_response("rerank")
            if not math.isfinite(float(score)):
                raise _invalid_response("rerank")
            by_index[index] = float(score)
        if len(by_index) > request.limit:
            raise _invalid_response("rerank")
        return tuple(
            RerankResult(request.candidates[index].id, by_index[index])
            for index in sorted(by_index)
        )


class HttpLLMProvider:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        transport: ProviderHttpTransport | None = None,
    ) -> None:
        if not base_url.strip() or not model.strip():
            raise ValueError("LLM provider configuration is invalid")
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._transport = transport or UrllibProviderTransport()

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

    async def complete(self, request: LLMRequest) -> LLMResult:
        status, body = self._transport.request(
            "POST",
            f"{self._base_url}/chat/completions",
            self._headers(),
            json.dumps(
                {
                    "model": self._model,
                    "messages": [
                        {"role": "system", "content": request.system},
                        {"role": "user", "content": request.user},
                    ],
                    "max_tokens": request.max_output_tokens,
                }
            ).encode("utf-8"),
        )
        if status not in (200, 201):
            raise _status_error(status, "llm")
        try:
            payload = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise _invalid_response("llm") from None
        choices = payload.get("choices") if isinstance(payload, dict) else None
        if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
            raise _invalid_response("llm")
        message = choices[0].get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise _invalid_response("llm")
        usage = payload.get("usage") if isinstance(payload, dict) else None
        input_tokens = usage.get("prompt_tokens") if isinstance(usage, dict) else None
        output_tokens = usage.get("completion_tokens") if isinstance(usage, dict) else None
        return LLMResult(
            text=content,
            model=str(payload.get("model") or self._model),
            input_tokens=input_tokens if isinstance(input_tokens, int) else 0,
            output_tokens=output_tokens if isinstance(output_tokens, int) else 0,
        )
