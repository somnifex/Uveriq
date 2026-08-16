from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from pi_rag.async_util import run_coroutine
from pi_rag.graph import GraphProcessorIdentity
from pi_rag.graph_extraction import ExtractionDraft, parse_extraction
from pi_rag.providers.contracts import LLMProvider, LLMRequest


@dataclass(frozen=True, slots=True)
class ExtractedEvidence:
    evidence_id: UUID
    text: str


class GraphExtractionError(RuntimeError):
    pass


class GraphExtractor(Protocol):
    @property
    def processor(self) -> GraphProcessorIdentity: ...

    def extract(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        canonical_document_id: UUID,
        evidence: tuple[ExtractedEvidence, ...],
    ) -> ExtractionDraft: ...


EXTRACTION_SYSTEM_PROMPT = (
    "You extract evidence-bound knowledge graph assertions from canonical evidence. "
    "Return only a JSON object with non-empty 'entities' and 'relationships' arrays. "
    "Every entity and relationship must cite at least one evidence_id from the provided "
    "evidence. Do not invent evidence ids. Do not include chain-of-thought or prose.\n\n"
    "Required JSON schema:\n"
    "{\n"
    '  "entities": [\n'
    '    {"key": "<stable-unique-string>", "canonical_name": "<name>", "entity_type": "<type>", '
    '"evidence_ids": ["<evidence-uuid>"], "confidence": 0.9, '
    '"mentions": [{"text": "<mention-text>", "evidence_id": "<evidence-uuid>", "start_char": 0, "end_char": 5}], '
    '"aliases": ["<alias>"]}\n'
    "  ],\n"
    '  "relationships": [\n'
    '    {"source_key": "<entity-key>", "target_key": "<entity-key>", "predicate": "<verb>", '
    '"evidence_ids": ["<evidence-uuid>"], "confidence": 0.9}\n'
    "  ]\n"
    "}\n"
    "Use the exact field names shown. 'key' is a short stable identifier you choose; "
    "relationships reference entities by that key via 'source_key'/'target_key'."
)


class LLMGraphExtractor:
    def __init__(
        self,
        *,
        provider: LLMProvider,
        processor: GraphProcessorIdentity,
        max_output_tokens: int = 1_500,
    ) -> None:
        if max_output_tokens < 1:
            raise ValueError("Extraction output budget must be positive")
        self._provider = provider
        self._processor = processor
        self._max_output_tokens = max_output_tokens

    @property
    def processor(self) -> GraphProcessorIdentity:
        return self._processor

    def extract(
        self,
        *,
        tenant_id: UUID,
        knowledge_base_id: UUID,
        canonical_document_id: UUID,
        evidence: tuple[ExtractedEvidence, ...],
    ) -> ExtractionDraft:
        if not evidence:
            raise GraphExtractionError("Graph extraction requires evidence.")
        request = LLMRequest(
            system=EXTRACTION_SYSTEM_PROMPT,
            user=self._build_user_prompt(evidence),
            max_output_tokens=self._max_output_tokens,
        )
        try:
            result = run_coroutine(self._provider.complete(request))
        except Exception as error:
            raise GraphExtractionError("Graph extraction provider failed.") from error
        try:
            draft = parse_extraction(result.text)
        except Exception as error:
            raise GraphExtractionError("Graph extraction output was invalid.") from error
        self._validate_evidence_scope(draft, evidence)
        return draft

    def _build_user_prompt(self, evidence: tuple[ExtractedEvidence, ...]) -> str:
        lines = ["Evidence (id: text):"]
        for item in evidence:
            lines.append(f"- {item.evidence_id}: {item.text}")
        lines.append(
            "Extract entities and relationships as JSON. Cite evidence_ids only from the list above."
        )
        return "\n".join(lines)

    def _validate_evidence_scope(
        self, draft: ExtractionDraft, evidence: tuple[ExtractedEvidence, ...]
    ) -> None:
        allowed = {item.evidence_id for item in evidence}
        for assertion in (*draft.entities, *draft.relationships):
            if not set(assertion.evidence_ids) <= allowed:
                raise GraphExtractionError(
                    "Graph extraction cited evidence outside the document version."
                )
