"""Broad typed falsification example extracts."""

from __future__ import annotations

from pathlib import Path

from pyprove.extract import extract_project

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_falsify_example_extracts_v2_obligation() -> None:
    result = extract_project(REPO_ROOT / "examples" / "falsify")
    assert result.has_errors is False, [d.to_dict() for d in result.diagnostics]
    record = result.functions[0]
    assert record.has_contracts is True
    assert {contract.kind for contract in record.contracts} >= {"requires", "ensures"}
