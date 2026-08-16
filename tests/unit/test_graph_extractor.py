from __future__ import annotations

import json
from uuid import UUID, uuid4

import pytest

from uveriq.graph import EntityAlias, GraphProcessorIdentity
from uveriq.graph_extractor import (
    ExtractedEvidence,
    GraphExtractionError,
    LLMGraphExtractor,
)
from uveriq.providers.contracts import LLMRequest, LLMResult

EVIDENCE_ID = UUID("50000000-0000-4000-8000-000000000001")
TENANT_ID = UUID("10000000-0000-4000-8000-000000001301")
KNOWLEDGE_BASE_ID = UUID("00000000-0000-4000-8000-000000001301")
CANONICAL_ID = UUID("70000000-0000-4000-8000-000000000001")


def processor() -> GraphProcessorIdentity:
    return GraphProcessorIdentity("openai-compatible", "graph-model", "1", "a" * 64)


def valid_extraction_payload() -> dict[str, object]:
    return {
        "entities": [
            {
                "key": "alpha",
                "canonical_name": "Alpha Policy",
                "entity_type": "policy",
                "evidence_ids": [str(EVIDENCE_ID)],
                "confidence": 0.9,
                "mentions": [
                    {
                        "text": "Alpha Policy",
                        "evidence_id": str(EVIDENCE_ID),
                        "start_char": 0,
                        "end_char": 12,
                    }
                ],
                "aliases": ["Alpha"],
            }
        ],
        "relationships": [
            {
                "source_key": "alpha",
                "target_key": "alpha",
                "predicate": "self_reference",
                "evidence_ids": [str(EVIDENCE_ID)],
            }
        ],
    }


class FakeLLMProvider:
    def __init__(self, *, text: str) -> None:
        self._text = text
        self.received: LLMRequest | None = None

    async def complete(self, request: LLMRequest) -> LLMResult:
        self.received = request
        return LLMResult(text=self._text, model="graph-model", input_tokens=10, output_tokens=20)


def evidence() -> tuple[ExtractedEvidence, ...]:
    return (ExtractedEvidence(EVIDENCE_ID, "Alpha Policy is owned by Beta Team."),)


def test_llm_graph_extractor_parses_provider_output() -> None:
    extractor = LLMGraphExtractor(
        provider=FakeLLMProvider(text=json.dumps(valid_extraction_payload())),
        processor=processor(),
    )
    draft = extractor.extract(
        tenant_id=TENANT_ID,
        knowledge_base_id=KNOWLEDGE_BASE_ID,
        canonical_document_id=CANONICAL_ID,
        evidence=evidence(),
    )
    assert draft.entities[0].key == "alpha"
    assert draft.mentions[0].entity_key == "alpha"
    assert draft.aliases == (EntityAlias("alpha", "Alpha"),)
    assert draft.relationships[0].predicate == "self_reference"
    received = extractor._provider.received  # type: ignore[attr-defined]
    assert received is not None
    assert "evidence" in received.user.lower()


def test_llm_graph_extractor_rejects_evidence_outside_document() -> None:
    payload = valid_extraction_payload()
    payload["entities"][0]["evidence_ids"] = [str(uuid4())]  # type: ignore[index]
    extractor = LLMGraphExtractor(
        provider=FakeLLMProvider(text=json.dumps(payload)),
        processor=processor(),
    )
    with pytest.raises(GraphExtractionError, match="outside the document version"):
        extractor.extract(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            canonical_document_id=CANONICAL_ID,
            evidence=evidence(),
        )


def test_llm_graph_extractor_wraps_invalid_json() -> None:
    extractor = LLMGraphExtractor(
        provider=FakeLLMProvider(text="not json"),
        processor=processor(),
    )
    with pytest.raises(GraphExtractionError, match="invalid"):
        extractor.extract(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            canonical_document_id=CANONICAL_ID,
            evidence=evidence(),
        )


def test_llm_graph_extractor_requires_evidence() -> None:
    extractor = LLMGraphExtractor(
        provider=FakeLLMProvider(text="{}"),
        processor=processor(),
    )
    with pytest.raises(GraphExtractionError, match="requires evidence"):
        extractor.extract(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            canonical_document_id=CANONICAL_ID,
            evidence=(),
        )


def test_llm_graph_extractor_wraps_provider_failure() -> None:
    class FailingProvider:
        async def complete(self, request: LLMRequest) -> LLMResult:
            raise RuntimeError("provider down")

    extractor = LLMGraphExtractor(
        provider=FailingProvider(),  # type: ignore[arg-type]
        processor=processor(),
    )
    with pytest.raises(GraphExtractionError, match="provider failed"):
        extractor.extract(
            tenant_id=TENANT_ID,
            knowledge_base_id=KNOWLEDGE_BASE_ID,
            canonical_document_id=CANONICAL_ID,
            evidence=evidence(),
        )
