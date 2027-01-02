"""pyprove dogfoods v2 contracts on a pure helper."""

from __future__ import annotations

from pathlib import Path

from pyprove.extract import extract_project
from pyprove.numeric import clamp_int

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_clamp_int_is_extracted_as_supported_v2_obligation() -> None:
    result = extract_project(REPO_ROOT, paths=("src/pyprove/numeric.py",))
    assert result.has_errors is False, [d.to_dict() for d in result.diagnostics]
    record = next(r for r in result.functions if r.item_path == "pyprove.numeric.clamp_int")
    assert record.supported is True
    assert [c.kind for c in record.contracts] == ["requires", "ensures", "ensures"]


def test_clamp_int_values() -> None:
    assert (clamp_int(10, 40, 120), clamp_int(500, 40, 120), clamp_int(80, 40, 120)) == (40, 120, 80)
