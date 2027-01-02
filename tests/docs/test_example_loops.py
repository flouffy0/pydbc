"""Nagini loops profile example."""

from __future__ import annotations

import ast
from pathlib import Path

from pyprove.extract import extract_project

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_loops_example_extracts_loop_invariant() -> None:
    result = extract_project(REPO_ROOT / "examples" / "loops")
    assert result.has_errors is False, [d.to_dict() for d in result.diagnostics]
    record = result.functions[0]
    assert "invariant" in [c.kind for c in record.contracts]
    assert "loops" in record.required_features


def test_examples_have_no_string_docstrings() -> None:
    root = REPO_ROOT / "examples"
    for name in ("kernel", "loops"):
        tree = ast.parse((root / name / "app.py").read_text(encoding="utf-8"))
        assert ast.get_docstring(tree) is None
        assert not any(isinstance(node, ast.Constant) and isinstance(node.value, str) for node in ast.walk(tree))
