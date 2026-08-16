from __future__ import annotations

import asyncio
import os

from pi_rag.providers import (
    EmbeddingRequest,
    HttpEmbeddingProvider,
    HttpRerankProvider,
    RerankCandidate,
    RerankRequest,
)
from pi_rag.vector_retrieval import EmbeddingIdentity, validate_vectors


def _require(name: str) -> str:
    value = os.getenv(name)
    if not value or not value.strip():
        raise ValueError("missing configuration")
    return value.strip()


async def run() -> None:
    base_url = _require("EMBEDDING_BASE_URL")
    api_key = _require("EMBEDDING_API_KEY")
    model = _require("EMBEDDING_MODEL")
    model_version = _require("EMBEDDING_MODEL_VERSION")
    dimensions = int(_require("EMBEDDING_DIMENSIONS"))
    if dimensions < 1:
        raise ValueError("invalid dimensions")

    rerank_base_url = _require("RERANK_BASE_URL")
    rerank_api_key = _require("RERANK_API_KEY")
    rerank_model = _require("RERANK_MODEL")

    embedding = HttpEmbeddingProvider(base_url, api_key, model, dimensions)
    result = await embedding.embed(EmbeddingRequest(("live provider smoke test",)))
    if result.model != model:
        raise ValueError("embedding model identity changed")
    validate_vectors(result.vectors, expected_count=1, dimensions=dimensions)

    reranker = HttpRerankProvider(rerank_base_url, rerank_api_key, rerank_model)
    reranked = await reranker.rerank(
        RerankRequest(
            "live provider smoke test",
            (
                RerankCandidate("a", "first candidate"),
                RerankCandidate("b", "second candidate"),
            ),
            2,
        )
    )
    if len(reranked) != 2 or {item.candidate_id for item in reranked} != {"a", "b"}:
        raise ValueError("rerank returned an unexpected result")

    identity = EmbeddingIdentity("openai-compatible", model, model_version, dimensions)
    print(f"Live provider smoke test verified for embedding model {identity.model}.")


def main() -> None:
    try:
        asyncio.run(run())
    except Exception as error:
        print(f"Live provider smoke test not verified: {error.__class__.__name__}.")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
