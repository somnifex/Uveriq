from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from uuid import UUID

ModelApprovalState = Literal["pending", "approved", "rejected"]
ModelProviderKind = Literal["embedding", "rerank", "llm", "vision"]


@dataclass(frozen=True, slots=True)
class ModelRegistryEntry:
    id: UUID
    provider: ModelProviderKind
    model: str
    revision: str | None
    dimensions: int | None
    license: str | None
    source: str | None
    approval_state: ModelApprovalState
    approved_by: str | None

    @property
    def approved(self) -> bool:
        return self.approval_state == "approved"


@dataclass(frozen=True, slots=True)
class ModelRegistryRecord:
    """Unpersisted descriptor built from runtime configuration.

    Secrets are never carried here; the registry records supply-chain
    metadata (provider/model/version/license/source/approval) only.
    """

    provider: ModelProviderKind
    model: str
    revision: str | None
    dimensions: int | None
    license: str | None
    source: str | None
    approval_state: ModelApprovalState
