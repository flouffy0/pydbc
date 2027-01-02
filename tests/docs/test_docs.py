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
        "docs/tutorial.md",
        "docs/how-to.md",
        "docs/reference.md",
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
        "docs/research/typed-kernel-probe.md",
        "docs/v0-6-coverage.md",
        "benchmarks/results/cache-benchmark.md",
        "artifacts/verification/report.md",
        "artifacts/verification/verify-human.txt",
        "artifacts/verification/verify-detailed.txt",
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

    for relative in (
        "examples/quickstart",
        "examples/struct_return",
        "examples/multi-backend",
        "examples/incremental",
    ):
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


def test_readme_clarifies_scope_cache_named_backends_and_incremental_example() -> None:
    text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    flat = " ".join(text.split())
    assert "never generates, updates, deletes or rewrites test files" in flat
    assert "--fresh" in flat
    assert "--no-cache" in flat
    assert "numeric slot" in flat.lower()
    assert "examples/incremental" in flat
    assert "scripts/run_incremental_timing.py" in flat
    assert "proof session starts" in text
    assert "--format detailed" in flat
    assert "equivalent to" in flat.lower()


def test_incremental_timing_artifact_matches_readme_measurements() -> None:
    artifact = json.loads(
        (REPO_ROOT / "artifacts" / "verification" / "incremental-timing.json").read_text(encoding="utf-8")
    )
    assert artifact["schema"] == "pyprove.incremental-timing.v1"
    assert artifact["backend"]["id"] == "nagini"
    assert artifact["backend"]["version"] == "nagini-1.3.1"
    assert artifact["date"] == "2027-01-01"
    assert artifact["host"]
    cold = artifact["runs"]["cold"]
    warm = artifact["runs"]["warm"]
    assert cold["exit_code"] == 0
    assert cold["cache_hits"] == 0
    assert cold["fresh_obligations"] == 2
    assert cold["adapter_spawns"] == 2
    assert cold["wall_seconds"] > 0
    assert cold["output"].count("provenance: fresh") == 2
    assert warm["exit_code"] == 0
    assert warm["cache_hits"] == 2
    assert warm["fresh_obligations"] == 0
    assert warm["adapter_spawns"] == 0
    assert warm["wall_seconds"] >= 0
    assert warm["output"].count("provenance: cache") == 2
    assert "provenance: fresh" not in warm["output"]
    how_to = (REPO_ROOT / "docs" / "how-to.md").read_text(encoding="utf-8")
    assert artifact["host"] in how_to
    assert artifact["date"] in how_to
    assert artifact["backend"]["version"] in how_to
    assert artifact["commands"]["cold"] in how_to
    assert artifact["commands"]["warm"] in how_to
    assert f"{cold['wall_seconds']:.2f} s" in how_to
    assert f"{warm['wall_seconds']:.2f} s" in how_to
    assert cold["output"].strip() in how_to
    assert warm["output"].strip() in how_to
    assert "host-dependent" in how_to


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
    for relative in (
        "README.md",
        "docs/tutorial.md",
        "docs/how-to.md",
        "docs/reference.md",
        "docs/grammar.md",
        "docs/contracts.md",
        "docs/backends.md",
        "docs/v2-coverage.md",
    ):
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


def test_tutorial_covers_real_proof_and_falsification() -> None:
    text = (REPO_ROOT / "docs" / "tutorial.md").read_text(encoding="utf-8")
    flat = " ".join(text.split())
    assert "uv sync --locked" in flat
    assert "pyprove setup examples/kernel --backend touchstone" in flat
    assert "pyprove verify examples/kernel --fresh --require proved --all" in flat
    assert "examples/falsify" in flat
    assert "pyprove setup examples/falsify --profile falsify" in flat
    assert "pyprove verify examples/falsify --fresh --require no-counterexample --all" in flat
    assert "not a proof" in flat.lower()
    assert "never satisfies" in flat.lower()


def test_reference_index_links_core_topics() -> None:
    text = (REPO_ROOT / "docs" / "reference.md").read_text(encoding="utf-8")
    for target in (
        "grammar.md",
        "contracts.md",
        "cli.md",
        "statuses.md",
        "backends.md",
        "diagnostics.md",
        "adr/README.md",
        "tutorial.md",
        "how-to.md",
    ):
        assert f"]({target})" in text, target


def test_backends_and_v2_coverage_state_mock_only_scope_and_probe_link() -> None:
    for relative in ("docs/backends.md", "docs/v2-coverage.md"):
        text = (REPO_ROOT / relative).read_text(encoding="utf-8")
        flat = " ".join(text.split())
        assert "mock-only" in flat.lower(), relative
        assert "research/typed-kernel-probe.md" in text, relative
        assert "measured scope" in flat.lower(), relative


def test_readme_quarantines_conformance_fixtures() -> None:
    text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "## Conformance fixtures" in text
    fixtures = text.split("## Conformance fixtures", 1)[1].split("\n## ", 1)[0]
    assert "not proof showcases" in fixtures.lower()
    assert "examples/struct_return" in fixtures
    assert "examples/multi-backend" in fixtures
    assert "mock" in fixtures.lower()
    quickstart = text.split("## Quickstart", 1)[1].split("\n## ", 1)[0]
    assert "mock" not in quickstart.lower()
