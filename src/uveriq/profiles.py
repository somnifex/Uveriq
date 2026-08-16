from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol
from uuid import UUID

from uveriq.chunking import configuration_sha256
from uveriq.domain import ChunkingStrategy


@dataclass(frozen=True, slots=True)
class ProfileSpec:
    tenant_id: UUID
    knowledge_base_id: UUID
    name: str
    strategy: ChunkingStrategy
    configuration: dict[str, object]


@dataclass(frozen=True, slots=True)
class ProfileResult:
    id: UUID
    version: int
    configuration_sha256: str
    created_at: datetime
    created: bool


class ProfileRepository(Protocol):
    def create(self, spec: ProfileSpec, configuration_hash: str) -> ProfileResult: ...


class ProfileService:
    def __init__(self, repository: ProfileRepository) -> None:
        self._repository = repository

    def create(self, spec: ProfileSpec) -> ProfileResult:
        if not spec.name.strip():
            raise ValueError("Profile name must not be empty")
        return self._repository.create(spec, configuration_sha256(spec.configuration))


class ProfileRouter(Protocol):
    def select(self, *, tenant_id: UUID, knowledge_base_id: UUID) -> ProfileSpec: ...


class DefaultProfileRouter:
    """Deterministic fallback until KB defaults and document overrides are modeled."""

    def select(self, *, tenant_id: UUID, knowledge_base_id: UUID) -> ProfileSpec:
        return ProfileSpec(
            tenant_id=tenant_id,
            knowledge_base_id=knowledge_base_id,
            name="default-structure",
            strategy=ChunkingStrategy.STRUCTURE_AWARE,
            configuration={"max_tokens": 320},
        )
