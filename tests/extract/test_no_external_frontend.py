"""icontract and deal are not supported or extracted."""

from __future__ import annotations

from pathlib import Path

from pyprove.extract import extract_project

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_icontract_and_deal_decorators_are_not_extracted(tmp_path: Path) -> None:
    source = (
        "from icontract import require\n"
        "from deal import ensure\n"
        "@require(lambda x: x >= 0)\n"
        '@ensure("result >= x")\n'
        "def f(x: int) -> int:\n"
        "    return x\n"
    )
    (tmp_path / "app.py").write_text(source, encoding="utf-8")
    result = extract_project(tmp_path)
    assert result.has_errors is False
    assert all(not record.has_contracts for record in result.functions)
    extract_text = (REPO_ROOT / "src" / "pyprove" / "extract.py").read_text(encoding="utf-8")
    assert "icontract" not in extract_text.lower()
    assert "deal" not in extract_text.lower()
