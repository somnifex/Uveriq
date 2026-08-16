"""Collect direct dependency license metadata and run the license gate.

Uses the declared dependency registries in ``uveriq._dependencies`` (kept in
sync with ``pyproject.toml`` and the workspace ``package.json`` files) so the
gate is deterministic and does not require network access or installed
``node_modules``. Emits an SBOM under ``.runtime/sbom/`` and exits non-zero when
a forbidden license is present.
"""

from __future__ import annotations

import sys
from pathlib import Path

from uveriq._dependencies import DIRECT_DEPENDENCIES, NODE_DIRECT_DEPENDENCIES
from uveriq.supply_chain import (
    DependencyLicense,
    evaluate,
    write_sbom,
)


def collect_dependencies() -> tuple[DependencyLicense, ...]:
    python = tuple(
        DependencyLicense(name, "", license_text, "pypi")
        for name, license_text in DIRECT_DEPENDENCIES.items()
    )
    node = tuple(
        DependencyLicense(name, "", license_text, "npm")
        for name, license_text in NODE_DIRECT_DEPENDENCIES.items()
    )
    return python + node


def main() -> int:
    dependencies = collect_dependencies()
    outcome = evaluate(dependencies)
    sbom_path = Path(".runtime/sbom/sbom.json")
    write_sbom(dependencies, sbom_path)
    print(f"SBOM written to {sbom_path} ({len(dependencies)} packages)")
    if outcome.review:
        print("License review (not blocking):")
        for dependency in outcome.review:
            print(f"  {dependency.name}: {dependency.license}")
    if outcome.forbidden:
        print("Forbidden licenses detected:")
        for dependency in outcome.forbidden:
            print(f"  {dependency.name}: {dependency.license}")
        return 1
    print(
        f"License gate passed ({len(outcome.accepted)} accepted, {len(outcome.review)} review)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
