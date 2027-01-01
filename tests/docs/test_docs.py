"""Tests for required documentation, schemas and ASCII sources."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_required_docs_and_schemas_exist_and_are_ascii() -> None:
    required = [
        "README.md",
        "AGENTS.md",
        "CHANGELOG.md",
        "SECURITY.md",
        "docs/contracts.md",
        "docs/statuses.md",
        "docs/cli.md",
        "docs/cache.md",
        "docs/adapter-protocol.md",
        "docs/rules.md",
        "docs/backends.md",
        "docs/sarif.md",
        "docs/test-retirement.md",
        "docs/benchmarks.md",
        "docs/verification.md",
        "docs/ci.md",
        "docs/research/backend-bakeoff.md",
        "docs/research/backend-corpus-matrix.md",
        "docs/v0-6-coverage.md",
        "benchmarks/results/cache-benchmark.md",
        "artifacts/verification/report.md",
    ]
    for relative in required:
        path = REPO_ROOT / relative
        assert path.is_file(), relative
        text = path.read_text(encoding="utf-8")
        assert all(ord(character) < 128 for character in text), relative
    for schema_path in sorted((REPO_ROOT / "schemas").glob("*.json")):
        schema = json.loads(schema_path.read_text(encoding="utf-8"))
        assert schema["$schema"] == "https://json-schema.org/draft/2020-12/schema"


def test_production_package_has_no_backend_dependencies() -> None:
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert project["project"]["dependencies"] == []
    dev = project["dependency-groups"]["dev"]
    assert any(item.startswith("crosshair-tool") for item in dev)
    assert any(item.startswith("touchstone-prover") for item in dev)
    assert (REPO_ROOT / "scripts" / "install-dev-backends.sh").is_file()
    assert (REPO_ROOT / "scripts" / "run_real_backends.py").is_file()
    assert (REPO_ROOT / "scripts" / "check-gates.sh").is_file()


def test_installer_is_not_referenced_by_production_code() -> None:
    for path in sorted((REPO_ROOT / "src").rglob("*.py")):
        assert "install-dev-backends" not in path.read_text(encoding="utf-8"), str(path)


def test_source_is_ascii() -> None:
    for directory in ("src", "adapters", "scripts", "tests", "benchmarks"):
        for path in (REPO_ROOT / directory).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            assert all(ord(character) < 128 for character in text), str(path)
