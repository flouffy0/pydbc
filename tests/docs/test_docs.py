from __future__ import annotations

import json
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_required_docs_and_schemas_exist_and_are_ascii() -> None:
    required = [
        "README.md",
        "AGENTS.md",
        "CHANGELOG.md",
        "docs/contracts.md",
        "docs/statuses.md",
        "docs/cli.md",
        "docs/cache.md",
        "docs/adapter-protocol.md",
        "docs/rules.md",
        "docs/backends.md",
        "docs/sarif.md",
        "docs/test-retirement.md",
        "docs/mcp.md",
        "docs/benchmarks.md",
        "docs/verification.md",
        "docs/research/backend-bakeoff.md",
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


def test_source_is_ascii() -> None:
    for directory in ("src", "adapters", "scripts", "tests", "benchmarks"):
        for path in (REPO_ROOT / directory).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            assert all(ord(character) < 128 for character in text), str(path)
