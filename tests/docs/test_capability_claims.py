"""All ADR references resolve to repository files."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_every_referenced_adr_has_a_repository_file() -> None:
    paths = [REPO_ROOT / "README.md", *sorted((REPO_ROOT / "docs").rglob("*.md"))]
    refs: set[str] = set()
    for path in paths:
        refs.update(re.findall(r"ADR-(\d{3,4})", path.read_text(encoding="utf-8")))
    adr_dir = REPO_ROOT / "docs" / "adr"
    files = {m.group(1) for f in adr_dir.glob("[0-9][0-9][0-9][0-9]-*.md") if (m := re.match(r"(\d{4})-", f.name))}
    missing = sorted(ref for ref in refs if f"{int(ref):04d}" not in files)
    assert missing == []


def _readme() -> str:
    return (REPO_ROOT / "README.md").read_text(encoding="utf-8")


def test_readme_quickstart_uses_real_kernel_setup() -> None:
    section = _readme().split("## Quickstart", 1)[1].split("\n## ", 1)[0]
    assert "pyprove setup" in section
    assert "examples/kernel" in section
    assert "touchstone" in section
    assert "mock" not in section.lower()


def test_readme_no_mock_headline_contract_block() -> None:
    text = _readme()
    assert 'backend="mock"' not in text
