"""Released v0.2.1 manifest stays parseable."""

from __future__ import annotations

import json
from pathlib import Path

from pyprove.diff import load_manifest_functions

FIXTURE = Path(__file__).parent / "v0.2.1_manifest.json"


def test_v021_manifest_fixture_is_frozen_and_loads() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert payload["schema"] == "pyprove.manifest.v2"
    assert payload["canonical_version"] == "pyprove.canonical.v2"
    ids = [record.item_path for record in load_manifest_functions(FIXTURE)]
    assert ids == [fn["id"] for fn in payload["functions"]]
    assert "app.double" in ids


def test_v021_contract_clauses_load_unchanged() -> None:
    payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert payload["contract_version"] == "pyprove.contract.v2"
    fixture_clauses = {
        (function["id"], clause["kind"], clause["canonical"])
        for function in payload["functions"]
        for clause in function["contracts"]
    }
    loaded_clauses = {
        (record.item_path, contract.kind, contract.canonical)
        for record in load_manifest_functions(FIXTURE)
        for contract in record.contracts
    }
    assert loaded_clauses == fixture_clauses
    assert fixture_clauses == {
        ("app.double", "requires", "x >= 0"),
        ("app.double", "ensures", "result() >= x"),
    }
