import asyncio
import json
from unittest import mock

import pytest

from pi_rag.providers import (
    EmbeddingRequest,
    HttpEmbeddingProvider,
    HttpLLMProvider,
    HttpRerankProvider,
    LLMRequest,
    ProviderError,
    ProviderErrorKind,
    RerankCandidate,
    RerankRequest,
    UrllibProviderTransport,
)


class FakeTransport:
    def __init__(self, responses) -> None:
        self.responses = list(responses)
        self.calls: list[tuple[str, str, dict[str, str], bytes | None]] = []

    def request(self, method, url, headers, body):
        self.calls.append((method, url, headers, body))
        return self.responses.pop(0)


def embedding_response(vectors, model="fixture-embedding"):
    return 200, json.dumps(
        {
            "data": [
                {"index": index, "embedding": vector}
                for index, vector in enumerate(vectors)
            ],
            "model": model,
        }
    ).encode()


def embedding(transport, *, dimensions=2, **kwargs) -> HttpEmbeddingProvider:
    return HttpEmbeddingProvider(
        "https://models.example.test",
        "secret-key",
        "fixture-embedding",
        dimensions,
        transport,
        **kwargs,
    )


def test_embedding_provider_parses_and_orders_vectors() -> None:
    transport = FakeTransport([embedding_response([[1.0, 2.0], [3.0, 4.0]])])
    result = asyncio.run(
        embedding(transport).embed(EmbeddingRequest(("one", "two")))
    )

    assert result.vectors == ((1.0, 2.0), (3.0, 4.0))
    assert result.model == "fixture-embedding"
    assert transport.calls[0][2]["Authorization"] == "Bearer secret-key"


def test_embedding_provider_batches_within_item_ceiling() -> None:
    transport = FakeTransport(
        [
            embedding_response([[1.0, 2.0], [3.0, 4.0]]),
            embedding_response([[5.0, 6.0]]),
        ]
    )
    result = asyncio.run(
        embedding(transport, max_items=2).embed(EmbeddingRequest(("a", "b", "c")))
    )

    assert len(transport.calls) == 2
    assert result.vectors == ((1.0, 2.0), (3.0, 4.0), (5.0, 6.0))


@pytest.mark.parametrize(
    ("status", "kind"),
    [
        (401, ProviderErrorKind.AUTHORIZATION),
        (403, ProviderErrorKind.AUTHORIZATION),
        (429, ProviderErrorKind.RATE_LIMITED),
        (400, ProviderErrorKind.INVALID_REQUEST),
        (422, ProviderErrorKind.INVALID_REQUEST),
        (503, ProviderErrorKind.UNAVAILABLE),
    ],
)
def test_embedding_provider_maps_status_codes_to_safe_errors(status, kind) -> None:
    transport = FakeTransport([(status, b"secret response body")])

    with pytest.raises(ProviderError) as error:
        asyncio.run(embedding(transport).embed(EmbeddingRequest(("one",))))

    assert error.value.kind == kind
    assert "secret response body" not in str(error.value)


@pytest.mark.parametrize(
    "payload",
    [
        b"not json",
        json.dumps({"data": []}).encode(),
        json.dumps({"data": [{"index": 0, "embedding": [1.0, 2.0, 3.0]}]}).encode(),
        json.dumps({"data": [{"index": 0, "embedding": [1.0, "bad"]}]}).encode(),
        json.dumps({"data": [{"index": 0, "embedding": [1.0, 2.0]}, {"index": 0, "embedding": [1.0, 2.0]}]}).encode(),
        json.dumps({"data": [{"index": 5, "embedding": [1.0, 2.0]}]}).encode(),
        json.dumps({"data": [{"index": 0, "embedding": [1.0, float("inf")]}]}).encode(),
    ],
)
def test_embedding_provider_rejects_malformed_output(payload) -> None:
    transport = FakeTransport([(200, payload)])

    with pytest.raises(ProviderError) as error:
        asyncio.run(embedding(transport).embed(EmbeddingRequest(("one",))))

    assert error.value.kind == ProviderErrorKind.TEMPORARY


def test_embedding_provider_rejects_dimension_mismatch() -> None:
    transport = FakeTransport([embedding_response([[1.0, 2.0, 3.0]])])

    with pytest.raises(ProviderError) as error:
        asyncio.run(embedding(transport, dimensions=2).embed(EmbeddingRequest(("one",))))

    assert error.value.kind == ProviderErrorKind.TEMPORARY


def test_rerank_provider_parses_indexed_scores() -> None:
    transport = FakeTransport(
        [
            (
                200,
                json.dumps(
                    {
                        "results": [
                            {"index": 1, "relevance_score": 0.9},
                            {"index": 0, "relevance_score": 0.4},
                        ]
                    }
                ).encode(),
            )
        ]
    )
    provider = HttpRerankProvider(
        "https://models.example.test", "secret-key", "fixture-rerank", transport
    )
    request = RerankRequest(
        "query",
        (RerankCandidate("a", "alpha"), RerankCandidate("b", "beta")),
        2,
    )

    results = asyncio.run(provider.rerank(request))

    assert [(item.candidate_id, item.score) for item in results] == [("a", 0.4), ("b", 0.9)]


@pytest.mark.parametrize(
    "payload",
    [
        b"not json",
        json.dumps({"results": [{"index": 0, "relevance_score": 0.5}, {"index": 0, "relevance_score": 0.6}]}).encode(),
        json.dumps({"results": [{"index": 9, "relevance_score": 0.5}]}).encode(),
        json.dumps({"results": [{"index": 0, "relevance_score": "high"}]}).encode(),
    ],
)
def test_rerank_provider_rejects_malformed_output(payload) -> None:
    transport = FakeTransport([(200, payload)])
    provider = HttpRerankProvider(
        "https://models.example.test", "secret-key", "fixture-rerank", transport
    )

    with pytest.raises(ProviderError) as error:
        asyncio.run(
            provider.rerank(
                RerankRequest("query", (RerankCandidate("a", "alpha"),), 1)
            )
        )

    assert error.value.kind == ProviderErrorKind.TEMPORARY


def test_rerank_provider_maps_rate_limit_to_retryable_error() -> None:
    transport = FakeTransport([(429, b"limited")])
    provider = HttpRerankProvider(
        "https://models.example.test", "secret-key", "fixture-rerank", transport
    )

    with pytest.raises(ProviderError) as error:
        asyncio.run(
            provider.rerank(
                RerankRequest("query", (RerankCandidate("a", "alpha"),), 1)
            )
        )

    assert error.value.kind == ProviderErrorKind.RATE_LIMITED
    assert error.value.retryable is True


def test_transport_maps_connection_failure_to_unavailable() -> None:
    transport = UrllibProviderTransport()

    with mock.patch(
        "pi_rag.providers.http.urlopen", side_effect=TimeoutError("connection timed out")
    ):
        with pytest.raises(ProviderError) as error:
            transport.request(
                "POST",
                "https://models.example.test/embeddings",
                {"Content-Type": "application/json"},
                b"{}",
            )

    assert error.value.kind == ProviderErrorKind.UNAVAILABLE
    assert "timed out" not in str(error.value)


def test_embedding_provider_sets_bearer_authorization_header() -> None:
    class RecordingTransport:
        def __init__(self) -> None:
            self.headers: dict[str, str] | None = None

        def request(self, method, url, headers, body):
            self.headers = headers
            return 200, json.dumps(
                {"data": [{"index": 0, "embedding": [1.0, 2.0]}]}
            ).encode()

    transport = RecordingTransport()
    provider = HttpEmbeddingProvider(
        "https://models.example.test", "key", "model", 2, transport
    )
    asyncio.run(provider.embed(EmbeddingRequest(("one",))))

    assert transport.headers["Authorization"] == "Bearer key"


def test_default_transport_is_urllib_based() -> None:
    provider = HttpEmbeddingProvider("https://models.example.test", "key", "model", 2)

    assert isinstance(provider._transport, UrllibProviderTransport)


def test_llm_provider_parses_chat_completion_response() -> None:
    transport = FakeTransport(
        [
            (
                200,
                json.dumps(
                    {
                        "model": "fixture-llm",
                        "choices": [{"message": {"content": '{"entities": []}'}}],
                        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
                    }
                ).encode(),
            )
        ]
    )
    provider = HttpLLMProvider(
        "https://models.example.test", "secret-key", "fixture-llm", transport
    )

    result = asyncio.run(
        provider.complete(LLMRequest("system", "user", max_output_tokens=100))
    )

    assert result.text == '{"entities": []}'
    assert result.model == "fixture-llm"
    assert result.input_tokens == 10
    assert result.output_tokens == 5
    assert transport.calls[0][2]["Authorization"] == "Bearer secret-key"


@pytest.mark.parametrize(
    "payload",
    [
        b"not json",
        json.dumps({"choices": []}).encode(),
        json.dumps({"choices": [{"message": {"content": ""}}]}).encode(),
        json.dumps({"choices": [{}]}).encode(),
    ],
)
def test_llm_provider_rejects_malformed_output(payload) -> None:
    transport = FakeTransport([(200, payload)])
    provider = HttpLLMProvider(
        "https://models.example.test", "secret-key", "fixture-llm", transport
    )

    with pytest.raises(ProviderError) as error:
        asyncio.run(provider.complete(LLMRequest("system", "user", 100)))

    assert error.value.kind == ProviderErrorKind.TEMPORARY
