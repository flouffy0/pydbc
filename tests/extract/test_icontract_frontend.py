"""icontract require extraction without importing icontract."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pyprove.extract import extract_project

if TYPE_CHECKING:
    from pathlib import Path


def test_icontract_require_from_import_and_qualified(tmp_path: Path) -> None:
    source = (
        "from icontract import require as req\n"
        "import icontract\n"
        "@req(lambda x: x >= 0)\n"
        "@icontract.require(lambda x: x <= 10)\n"
        "def f(x: int) -> int:\n"
        "    return x\n"
    )
    (tmp_path / "app.py").write_text(source, encoding="utf-8")
    result = extract_project(tmp_path)
    assert result.has_errors is False, [d.to_dict() for d in result.diagnostics]
    record = result.functions[0]
    assert [(c.kind, c.canonical) for c in record.contracts] == [("requires", "x >= 0"), ("requires", "x <= 10")]
    assert record.supported is True
