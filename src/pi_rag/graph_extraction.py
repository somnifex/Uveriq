from __future__ import annotations

import json
from dataclasses import dataclass
from uuid import UUID

from pi_rag.graph import EntityAlias, EntityAssertion, EntityMention, RelationshipAssertion


class ExtractionError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ExtractionDraft:
    entities: tuple[EntityAssertion, ...]
    relationships: tuple[RelationshipAssertion, ...]
    mentions: tuple[EntityMention, ...]
    aliases: tuple[EntityAlias, ...]


def _require_text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ExtractionError(f"{field} must be a non-empty string")
    return value.strip()


def _require_confidence(value: object) -> float:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ExtractionError("confidence must be a number")
    if not 0 <= float(value) <= 1:
        raise ExtractionError("confidence must be between 0 and 1")
    return float(value)


def _require_uuid(value: object) -> UUID:
    if not isinstance(value, str):
        raise ExtractionError("evidence id must be a UUID string")
    try:
        return UUID(value)
    except ValueError:
        raise ExtractionError("evidence id must be a valid UUID") from None


def _require_uuid_list(value: object) -> tuple[UUID, ...]:
    if not isinstance(value, list) or not value:
        raise ExtractionError("evidence ids must be a non-empty list")
    return tuple(_require_uuid(item) for item in value)


def parse_extraction(text: str) -> ExtractionDraft:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        raise ExtractionError("extraction output is not valid JSON") from None
    if not isinstance(payload, dict):
        raise ExtractionError("extraction output must be an object")

    entities_value = payload.get("entities")
    if not isinstance(entities_value, list) or not entities_value:
        raise ExtractionError("extraction must include entities")
    relationships_value = payload.get("relationships")
    if not isinstance(relationships_value, list) or not relationships_value:
        raise ExtractionError("extraction must include relationships")

    entities: list[EntityAssertion] = []
    mentions: list[EntityMention] = []
    aliases: list[EntityAlias] = []
    keys: set[str] = set()
    for index, raw in enumerate(entities_value):
        if not isinstance(raw, dict):
            raise ExtractionError("entity must be an object")
        key = _require_text(raw.get("key"), f"entities[{index}].key")
        if key in keys:
            raise ExtractionError("entity keys must be unique")
        keys.add(key)
        canonical_name = _require_text(raw.get("canonical_name"), "canonical_name")
        entity_type = _require_text(raw.get("entity_type"), "entity_type")
        evidence_ids = _require_uuid_list(raw.get("evidence_ids"))
        confidence = _require_confidence(raw.get("confidence", 1.0))
        entities.append(
            EntityAssertion(key, canonical_name, entity_type, evidence_ids, confidence)
        )
        for mention_index, mention in enumerate(raw.get("mentions") or []):
            if not isinstance(mention, dict):
                raise ExtractionError("mention must be an object")
            mentions.append(
                EntityMention(
                    entity_key=key,
                    mention_text=_require_text(mention.get("text"), "mention.text"),
                    evidence_id=_require_uuid(mention.get("evidence_id")),
                    start_char=int(mention.get("start_char", 0)),
                    end_char=int(mention.get("end_char", 0)),
                )
            )
        for alias_index, alias in enumerate(raw.get("aliases") or []):
            if not isinstance(alias, str) or not alias.strip():
                raise ExtractionError("alias must be a non-empty string")
            aliases.append(EntityAlias(entity_key=key, alias=alias.strip()))

    relationships: list[RelationshipAssertion] = []
    for index, raw in enumerate(relationships_value):
        if not isinstance(raw, dict):
            raise ExtractionError("relationship must be an object")
        source_key = _require_text(raw.get("source_key"), "source_key")
        target_key = _require_text(raw.get("target_key"), "target_key")
        if source_key not in keys or target_key not in keys:
            raise ExtractionError("relationship references an unknown entity key")
        relationships.append(
            RelationshipAssertion(
                source_key=source_key,
                target_key=target_key,
                predicate=_require_text(raw.get("predicate"), "predicate"),
                evidence_ids=_require_uuid_list(raw.get("evidence_ids")),
                confidence=_require_confidence(raw.get("confidence", 1.0)),
            )
        )

    return ExtractionDraft(
        tuple(entities),
        tuple(relationships),
        tuple(mentions),
        tuple(aliases),
    )
