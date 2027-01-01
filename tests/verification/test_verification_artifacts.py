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
    assert cold["summary"]["cache_hits"] == 0
    assert cold["summary"]["fresh_obligations"] == 2
    assert cold["summary"]["adapter_spawns"] == 2
    assert warm["summary"]["cache_hits"] == 2
    assert warm["summary"]["fresh_obligations"] == 0
    assert warm["summary"]["adapter_spawns"] == 0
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
    human = (ARTIFACTS / "verify-human.txt").read_text(encoding="utf-8")
    assert "proof session starts" in human
    assert "collected 2 obligations" in human
    assert "app.py .." in human
    assert "cache: hits=2 fresh=0 adapter_spawns=0" in human
    assert "2 proved" in human
    assert "FAILURES" not in human
    assert "\x1b" not in human
    assert all(ord(character) < 128 for character in human)
    detailed = (ARTIFACTS / "verify-detailed.txt").read_text(encoding="utf-8")
    assert "pyprove verify [PASS]" in detailed
    assert "gate: require=proved passed=passed total=2 unsatisfied=0" in detailed
    assert "cache: hits=2 fresh=0 adapter_spawns=0" in detailed
    assert "clauses:" in detailed
    assert "location: app.py:" in detailed
    assert all(ord(character) < 128 for character in detailed)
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
