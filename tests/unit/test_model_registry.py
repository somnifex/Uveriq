from uuid import uuid4

from pi_rag.model_registry import ModelRegistryEntry, ModelRegistryRecord


def test_registry_entry_approved_flag_reflects_state() -> None:
    approved = ModelRegistryEntry(
        uuid4(),
        "embedding",
        "text-embedding-3-small",
        "v1",
        1536,
        "MIT",
        "openai",
        "approved",
        "ops",
    )
    pending = ModelRegistryEntry(
        uuid4(),
        "llm",
        "gpt-4o",
        None,
        None,
        None,
        None,
        "pending",
        None,
    )
    assert approved.approved is True
    assert pending.approved is False


def test_registry_record_never_carries_secrets() -> None:
    record = ModelRegistryRecord(
        provider="embedding",
        model="text-embedding-3-small",
        revision="v1",
        dimensions=1536,
        license="MIT",
        source="openai",
        approval_state="pending",
    )
    # The supply-chain record intentionally has no field for api keys or tokens.
    assert not hasattr(record, "api_key")
    assert not hasattr(record, "token")
    assert record.approval_state == "pending"
