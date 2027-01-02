"""Real quickstart kernel example."""

from __future__ import annotations

import ast
from pathlib import Path

from pyprove.extract import extract_project

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_kernel_example_uses_v2_and_extracts() -> None:
    root = REPO_ROOT / "examples" / "kernel"
    assert "@pyprove" in (root / "app.py").read_text(encoding="utf-8")
    result = extract_project(root)
    assert result.has_errors is False, [d.to_dict() for d in result.diagnostics]
    assert [c.kind for c in result.functions[0].contracts] == ["requires", "ensures"]


def test_kernel_example_has_no_docstring_string() -> None:
    root = REPO_ROOT / "examples" / "kernel"
    tree = ast.parse((root / "app.py").read_text(encoding="utf-8"))
    func = next(node for node in tree.body if isinstance(node, ast.FunctionDef))
    assert ast.get_docstring(func) is None


def test_examples_have_no_string_docstrings() -> None:
    root = REPO_ROOT / "examples"
    for name in ("kernel", "loops"):
        tree = ast.parse((root / name / "app.py").read_text(encoding="utf-8"))
        assert ast.get_docstring(tree) is None
        assert not any(isinstance(node, ast.Constant) and isinstance(node.value, str) for node in ast.walk(tree))
