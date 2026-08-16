import asyncio

from uveriq.providers import (
    EmbeddingProvider,
    EmbeddingRequest,
    EmbeddingResult,
    LLMProvider,
    ProviderError,
    ProviderErrorKind,
    RerankProvider,
    VisionProvider,
)


class FakeEmbeddingProvider:
    async def embed(self, request: EmbeddingRequest) -> EmbeddingResult:
        return EmbeddingResult(
            vectors=tuple((float(index),) for index, _text in enumerate(request.texts)),
            model="fake",
        )


def test_provider_protocols_expose_only_provider_neutral_operations() -> None:
    assert EmbeddingProvider.embed.__name__ == "embed"
    assert RerankProvider.rerank.__name__ == "rerank"
    assert LLMProvider.complete.__name__ == "complete"
    assert VisionProvider.describe.__name__ == "describe"


def test_fake_provider_can_implement_embedding_boundary_without_sdk_types() -> None:
    result = asyncio.run(FakeEmbeddingProvider().embed(EmbeddingRequest(texts=("one", "two"))))

    assert result.vectors == ((0.0,), (1.0,))
    assert result.model == "fake"


def test_provider_error_classifies_retry_without_connection_details() -> None:
    temporary = ProviderError(ProviderErrorKind.TEMPORARY, "provider temporarily unavailable")
    invalid = ProviderError(ProviderErrorKind.INVALID_REQUEST, "request was rejected")

    assert temporary.retryable is True
    assert invalid.retryable is False
    assert set(vars(temporary)) == {"kind"}
