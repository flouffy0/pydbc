"""Tests for deterministic CLI verification artifacts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from tests.schema_validation import schema_errors

ROOT = Path(__file__).resolve().parents[2]
ARTIFACTS = ROOT / "artifacts" / "verification"


def _load(name: str) -> dict[str, Any]:
    return json.loads((ARTIFACTS / name).read_text(encoding="utf-8"))


def test_verification_artifacts_exist_and_match_scenarios() -> None:
    manifest = _load("manifest.json")
    assert manifest["schema"] == "pyprove.manifest.v2"
    cold = _load("verify-cold.json")
    warm = _load("verify-warm.json")
    change = _load("verify-change.json")
    assert cold["passed"] is True
    assert warm["passed"] is True
    assert all(row["provenance"] == "fresh" for row in cold["obligations"])
    assert all(row["provenance"] == "cache" for row in warm["obligations"])
    by_id = {row["obligation_id"]: row for row in change["obligations"]}
    assert by_id["app.double:contract"]["provenance"] == "fresh"
    assert by_id["app.square:contract"]["provenance"] == "cache"
    rules = _load("rules-fail.json")
    assert rules["passed"] is False
    assert any(row["code"] == "PYPROVE-RULE-FAILED" for row in rules["rules"])
    nonproved = _load("verify-nonproved.json")
    assert nonproved["obligations"][0]["provenance"] == "fresh"
    sarif = _load("verify.sarif")
    assert sarif["version"] == "2.1.0"
    assert (ARTIFACTS / "verify-human.txt").is_file()
    assert "FAIL" in (ARTIFACTS / "preflight-fail.txt").read_text(encoding="utf-8")
    lines = (ARTIFACTS / "cli-transcript.jsonl").read_text(encoding="utf-8").splitlines()
    assert lines
    assert all("command" in json.loads(line) for line in lines)
    schema = json.loads((ROOT / "schemas" / "report.schema.json").read_text(encoding="utf-8"))
    for name in (
        "verify-cold.json",
        "verify-warm.json",
        "verify-change.json",
        "rules-fail.json",
        "verify-nonproved.json",
    ):
        assert schema_errors(_load(name), schema) == [], name
