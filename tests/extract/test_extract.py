"""Tests for AST-only contract extraction."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pyprove.extract import extract_project
from pyprove.manifest import build_manifest

if TYPE_CHECKING:
    from pathlib import Path


def test_extraction_never_executes_user_code(tmp_path: Path) -> None:
    sentinel = tmp_path / "sentinel.txt"
    (tmp_path / "app.py").write_text(
        "from pathlib import Path\n"
        f"Path({str(sentinel)!r}).write_text('executed')\n"
        "from pyprove import requires\n"
        "@requires('x >= 0')\n"
        "def double(x: int) -> int:\n"
        "    return 2 * x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert not sentinel.exists()
    assert [record.item_path for record in result.functions] == ["app.double"]
    assert result.functions[0].supported is True


def test_extraction_supports_qualified_pyprove_decorators(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "import pyprove\n"
        "@pyprove.requires('x > 0')\n"
        "@pyprove.ensures('result >= 0')\n"
        "def positive(x: int) -> int:\n"
        "    return x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is False
    assert result.functions[0].contracts[0].kind == "requires"
    assert result.functions[0].supported is True


def test_loop_marks_function_unsupported_but_keeps_contract(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import requires\n"
        "@requires('x >= 0')\n"
        "def loop(x: int) -> int:\n"
        "    total = 0\n"
        "    for i in range(x):\n"
        "        total += i\n"
        "    return total\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.functions[0].supported is False
    assert "For" in (result.functions[0].unsupported_reason or "")


def test_malformed_decorator_is_a_fail_closed_diagnostic(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(
        "from pyprove import requires\n@requires(123)\ndef bad(x: int) -> int:\n    return x\n",
        encoding="utf-8",
    )
    result = extract_project(tmp_path)
    assert result.has_errors is True
    assert any(diagnostic.code == "PYPROVE-EXTRACT-002" for diagnostic in result.diagnostics)


def test_module_and_closure_digest_are_stable_and_sensitive(tmp_path: Path) -> None:
    source = "from pyprove import requires\nCONST = 2\n@requires('x >= 0')\ndef double(x: int) -> int:\n    return CONST * x\n"
    (tmp_path / "app.py").write_text(source, encoding="utf-8")
    first = extract_project(tmp_path)
    second = extract_project(tmp_path)
    assert first.closure_digest == second.closure_digest
    assert first.declarations_digest == second.declarations_digest
    (tmp_path / "app.py").write_text(source.replace("CONST = 2", "CONST = 3"), encoding="utf-8")
    third = extract_project(tmp_path)
    assert third.closure_digest != first.closure_digest
    assert third.declarations_digest != first.declarations_digest


def test_manifest_is_deterministic(tmp_path: Path, simple_source: str) -> None:
    (tmp_path / "app.py").write_text(simple_source, encoding="utf-8")
    manifest = build_manifest(extract_project(tmp_path))
    assert manifest.to_json() == manifest.to_json()
    data = manifest.to_dict()
    assert data["schema"] == "pyprove.manifest.v1"
    assert data["functions"][0]["id"] == "app.double"
    assert data["functions"][0]["contracts"][0]["contract_id"] == "app.double:requires:0"
