"""Tests for required documentation, schemas and ASCII sources."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_required_docs_and_schemas_exist_and_are_ascii() -> None:
    required = [
        "README.md",
        "LICENSE-MIT",
        "LICENSE-APACHE",
        "AGENTS.md",
        "CHANGELOG.md",
        "SECURITY.md",
        "docs/contracts.md",
        "docs/grammar.md",
        "docs/v2-coverage.md",
        "docs/research/backend-corpus-matrix-v2.md",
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


def _readme_python_blocks() -> list[str]:
    text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    lines = text.splitlines()
    blocks: list[str] = []
    current: list[str] | None = None
    for line in lines:
        if line.startswith("```python"):
            current = []
            continue
        if line.startswith("```"):
            if current is not None:
                blocks.append("\n".join(current) + "\n")
            current = None
            continue
        if current is not None:
            current.append(line)
    return blocks


def test_readme_python_examples_are_valid_v2_targets(tmp_path: Path) -> None:
    from pyprove.extract import extract_project  # noqa: PLC0415 - docs test imports extraction lazily

    blocks = _readme_python_blocks()
    assert len(blocks) >= 2
    for index, block in enumerate(blocks):
        root = tmp_path / f"block{index}"
        root.mkdir()
        (root / "app.py").write_text(block, encoding="utf-8")
        result = extract_project(root)
        assert result.has_errors is False, [diagnostic.to_dict() for diagnostic in result.diagnostics]
        assert result.functions
        assert any(record.has_contracts for record in result.functions)


def test_quickstart_and_struct_examples_extract_without_errors() -> None:
    from pyprove.extract import extract_project  # noqa: PLC0415 - docs test imports extraction lazily

    for relative in ("examples/quickstart", "examples/struct_return", "examples/multi-backend"):
        result = extract_project(REPO_ROOT / relative)
        assert result.has_errors is False, [diagnostic.to_dict() for diagnostic in result.diagnostics]
        assert any(record.has_contracts for record in result.functions)


def test_readme_omits_legacy_migration_bullet_and_fixed_backend_table() -> None:
    text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "does not support v0.1 string decorators" not in text
    assert "| Adapter | Proof strength |" not in text
    assert "PYPROVE-MIGRATION-V1" not in text
    assert "pyprove-adapter/1" in text
    assert "examples/multi-backend" in text


def test_multi_backend_example_keeps_ordered_attempts() -> None:
    from pyprove.verify import VerifyOptions, run_verify  # noqa: PLC0415 - docs test imports verification lazily

    root = REPO_ROOT / "examples" / "multi-backend"
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    assert result.passed is True
    evidence = result.evidences[0]
    assert evidence.status.value == "proved"
    assert evidence.backend_id == "primary"
    assert [(attempt.backend_id, attempt.status.value) for attempt in evidence.attempts] == [
        ("primary", "proved"),
        ("secondary", "unknown"),
    ]


def test_license_files_exist_and_are_ascii() -> None:
    for relative in ("LICENSE-MIT", "LICENSE-APACHE", "CONTRIBUTING.md"):
        path = REPO_ROOT / relative
        assert path.is_file(), relative
        text = path.read_text(encoding="utf-8")
        assert all(ord(character) < 128 for character in text), relative


def test_manifest_schema_matches_v2_versions() -> None:
    schema = json.loads((REPO_ROOT / "schemas" / "manifest.schema.json").read_text(encoding="utf-8"))
    assert schema["title"] == "pyprove.manifest.v2"
    assert schema["properties"]["schema"]["const"] == "pyprove.manifest.v2"
    assert schema["properties"]["contract_version"]["const"] == "pyprove.contract.v2"
    assert schema["properties"]["canonical_version"]["const"] == "pyprove.canonical.v2"
    assert "classes" in schema["required"]


def test_markdown_relative_links_exist() -> None:
    import re  # noqa: PLC0415 - docs test regex helper

    pattern = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    for relative in ("README.md", "docs/grammar.md", "docs/contracts.md", "docs/backends.md"):
        path = REPO_ROOT / relative
        text = path.read_text(encoding="utf-8")
        for target in pattern.findall(text):
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean = target.split("#", 1)[0].strip()
            if not clean:
                continue
            candidate = (path.parent / clean).resolve()
            assert candidate.exists(), f"{relative}: missing link target {target!r}"
