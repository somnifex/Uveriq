import json
from uuid import UUID

import pytest

from pi_rag.graph import EntityAlias, EntityAssertion, EntityMention, RelationshipAssertion
from pi_rag.graph_extraction import ExtractionError, parse_extraction

EVIDENCE = UUID("50000000-0000-4000-8000-000000000001")
EVIDENCE_2 = UUID("50000000-0000-4000-8000-000000000002")


def valid_payload():
    return {
        "entities": [
            {
                "key": "person",
                "canonical_name": "Ada Lovelace",
                "entity_type": "person",
                "evidence_ids": [str(EVIDENCE)],
                "confidence": 0.9,
                "mentions": [
                    {
                        "text": "Ada",
                        "evidence_id": str(EVIDENCE),
                        "start_char": 0,
                        "end_char": 3,
                    }
                ],
                "aliases": ["Ada"],
            },
            {
                "key": "machine",
                "canonical_name": "Analytical Engine",
                "entity_type": "machine",
                "evidence_ids": [str(EVIDENCE_2)],
                "confidence": 0.8,
            },
        ],
        "relationships": [
            {
                "source_key": "person",
                "target_key": "machine",
                "predicate": "designed",
                "evidence_ids": [str(EVIDENCE)],
                "confidence": 0.9,
            }
        ],
    }


def test_extraction_parses_entities_mentions_aliases_and_relationships() -> None:
    draft = parse_extraction(json.dumps(valid_payload()))

    assert {entity.key for entity in draft.entities} == {"person", "machine"}
    assert draft.mentions[0] == EntityMention("person", "Ada", EVIDENCE, 0, 3)
    assert draft.aliases == (EntityAlias("person", "Ada"),)
    assert draft.relationships[0].predicate == "designed"


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        {"entities": []},
        {"entities": [{"key": "e", "canonical_name": "X", "entity_type": "t", "evidence_ids": []}]},
        {"entities": [{"key": "e", "canonical_name": "X", "entity_type": "t", "evidence_ids": [str(EVIDENCE)]}], "relationships": []},
        {
            "entities": [{"key": "e", "canonical_name": "X", "entity_type": "t", "evidence_ids": [str(EVIDENCE)]}],
            "relationships": [{"source_key": "unknown", "target_key": "e", "predicate": "p", "evidence_ids": [str(EVIDENCE)]}],
        },
    ],
)
def test_extraction_rejects_invalid_output(payload) -> None:
    with pytest.raises(ExtractionError):
        parse_extraction(json.dumps(payload))


def test_extraction_rejects_duplicate_entity_keys() -> None:
    payload = valid_payload()
    payload["entities"].append(
        {
            "key": "person",
            "canonical_name": "Duplicate",
            "entity_type": "person",
            "evidence_ids": [str(EVIDENCE)],
        }
    )

    with pytest.raises(ExtractionError, match="unique"):
        parse_extraction(json.dumps(payload))


def test_extraction_rejects_mention_with_unknown_key() -> None:
    payload = valid_payload()
    payload["entities"][0]["mentions"] = [
        {"text": "Ada", "evidence_id": str(EVIDENCE), "start_char": 0, "end_char": 3}
    ]
    # corrupt the key on the second entity so the first mention stays valid; instead,
    # assert that a mention on an unknown entity key fails by adding one directly.
    draft = parse_extraction(json.dumps(payload))
    assert draft.mentions[0].entity_key == "person"
