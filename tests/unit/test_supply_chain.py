import tempfile
from pathlib import Path

from pi_rag.supply_chain import (
    DependencyLicense,
    classify,
    evaluate,
    write_sbom,
)


def test_classify_accepts_mit_apache_bsd() -> None:
    assert classify("MIT") == "accepted"
    assert classify("Apache-2.0") == "accepted"
    assert classify("BSD-3-Clause") == "accepted"
    assert classify("ISC") == "accepted"


def test_classify_flags_lgpl_and_ccby_for_review_only() -> None:
    assert classify("LGPL-3.0-only") == "review"
    assert classify("Apache-2.0 AND LGPL-3.0-or-later") == "review"
    assert classify("CC-BY-4.0") == "review"


def test_classify_blocks_copyleft_and_non_oss() -> None:
    assert classify("AGPL-3.0-only") == "forbidden"
    assert classify("SSPL-1.0") == "forbidden"
    assert classify("BSL-1.1") == "forbidden"
    assert classify("Elastic-2.0") == "forbidden"


def test_classify_routes_unknown_to_review() -> None:
    assert classify("unknown") == "review"
    assert classify("") == "review"
    assert classify("None") == "review"


def test_evaluate_passes_with_review_but_not_forbidden() -> None:
    dependencies = (
        DependencyLicense("fastapi", "0.141", "MIT", "pypi"),
        DependencyLicense("psycopg", "3.2", "LGPL-3.0-only", "pypi"),
        DependencyLicense("caniuse-lite", "1.0", "CC-BY-4.0", "npm"),
    )
    outcome = evaluate(dependencies)
    assert outcome.passed is True
    assert len(outcome.forbidden) == 0
    assert len(outcome.review) == 2
    assert len(outcome.accepted) == 1


def test_evaluate_fails_on_forbidden() -> None:
    dependencies = (
        DependencyLicense("evil-dep", "1.0", "AGPL-3.0-only", "pypi"),
        DependencyLicense("fastapi", "0.141", "MIT", "pypi"),
    )
    outcome = evaluate(dependencies)
    assert outcome.passed is False
    assert len(outcome.forbidden) == 1


def test_write_sbom_emits_stable_spdx_record() -> None:
    dependencies = (
        DependencyLicense("fastapi", "0.141", "MIT", "pypi"),
        DependencyLicense("psycopg", "3.2", "LGPL-3.0-only", "pypi"),
    )
    directory = Path(tempfile.gettempdir()) / "pi-rag-supply-chain-test"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "sbom.json"
    try:
        write_sbom(dependencies, path)
        content = path.read_text(encoding="utf-8")
        assert "SPDX-2.3" in content
        assert "fastapi" in content
        assert "LGPL-3.0-only" in content
        assert content.endswith("\n")
    finally:
        path.unlink(missing_ok=True)
