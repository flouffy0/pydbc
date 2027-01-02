"""Real quickstart kernel example."""

from __future__ import annotations

from pathlib import Path

from pyprove.extract import extract_project

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_kernel_example_uses_v2_and_extracts() -> None:
    root = REPO_ROOT / "examples" / "kernel"
    assert "@pyprove" in (root / "app.py").read_text(encoding="utf-8")
    result = extract_project(root)
    assert result.has_errors is False, [d.to_dict() for d in result.diagnostics]
    assert [c.kind for c in result.functions[0].contracts] == ["requires", "ensures"]
