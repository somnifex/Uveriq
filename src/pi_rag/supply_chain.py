"""License classification and supply-chain gate for direct dependencies.

This module is engineering risk identification, not legal advice. It classifies
declared license metadata into forbidden (fails the gate), review (surfaced for
legal review without failing), and acceptable buckets, and produces a SBOM
record for a direct dependency inventory.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

FORBIDDEN_LICENSES: tuple[str, ...] = (
    "AGPL",
    "AGPL-3.0",
    "AGPL-3.0-only",
    "AGPL-3.0-or-later",
    "SSPL",
    "SSPL-1.0",
    "BSL",
    "BSL-1.1",
    "Elastic",
    "Elastic-2.0",
)

REVIEW_LICENSES: tuple[str, ...] = (
    "LGPL",
    "LGPL-2.0",
    "LGPL-2.0-only",
    "LGPL-2.0-or-later",
    "LGPL-2.1",
    "LGPL-2.1-only",
    "LGPL-2.1-or-later",
    "LGPL-3.0",
    "LGPL-3.0-only",
    "LGPL-3.0-or-later",
    "CC-BY",
    "CC-BY-4.0",
    "CC-BY-SA",
    "CC-BY-SA-4.0",
    "CC-BY-NC",
)


@dataclass(frozen=True, slots=True)
class DependencyLicense:
    name: str
    version: str
    license: str
    ecosystem: str


@dataclass(frozen=True, slots=True)
class LicenseGateOutcome:
    forbidden: tuple[DependencyLicense, ...]
    review: tuple[DependencyLicense, ...]
    accepted: tuple[DependencyLicense, ...]

    @property
    def passed(self) -> bool:
        return not self.forbidden


def _matches(license: str, patterns: tuple[str, ...]) -> bool:
    normalized = license.strip().upper()
    return any(pattern.upper() in normalized for pattern in patterns)


def classify(license: str) -> str:
    if not license or license.strip().lower() in {"unknown", "none", ""}:
        return "review"
    if _matches(license, FORBIDDEN_LICENSES):
        return "forbidden"
    if _matches(license, REVIEW_LICENSES):
        return "review"
    return "accepted"


def evaluate(dependencies: tuple[DependencyLicense, ...]) -> LicenseGateOutcome:
    forbidden: list[DependencyLicense] = []
    review: list[DependencyLicense] = []
    accepted: list[DependencyLicense] = []
    for dependency in dependencies:
        bucket = classify(dependency.license)
        if bucket == "forbidden":
            forbidden.append(dependency)
        elif bucket == "review":
            review.append(dependency)
        else:
            accepted.append(dependency)
    return LicenseGateOutcome(
        tuple(forbidden),
        tuple(review),
        tuple(accepted),
    )


def write_sbom(dependencies: tuple[DependencyLicense, ...], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "spdx_version": "SPDX-2.3",
        "data_license": "CC0-1.0",
        "generated_by": "pi-rag-supply-chain",
        "packages": [
            {
                "name": dependency.name,
                "version": dependency.version,
                "license": dependency.license,
                "ecosystem": dependency.ecosystem,
            }
            for dependency in dependencies
        ],
    }
    path.write_text(json.dumps(record, indent=2, sort_keys=True) + "\n", encoding="utf-8")
