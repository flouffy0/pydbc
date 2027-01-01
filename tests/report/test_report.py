"""Tests for JSON, human and SARIF verification reports."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

from tests.conftest import run_cli, write_project
from tests.schema_validation import schema_errors

from pyprove.diagnostics import Diagnostic
from pyprove.report import build_report_dict, render_human, render_json, render_sarif
from pyprove.status import Status, evaluate_gate
from pyprove.verify import VerifyOptions, run_verify

REPO_ROOT = Path(__file__).resolve().parents[2]

SOURCE = "from pyprove import pyprove, requires\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    return 2 * x\n"


def test_json_report_shape_is_deterministic_and_has_all_status_counts(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    first = render_json(result, view="all")
    second = render_json(result, view="all")
    assert first == second
    payload = json.loads(first)
    assert payload["schema"] == "pyprove.report.v1"
    assert set(payload["summary"]["counts"]) == {
        "proved",
        "bounded_proved",
        "runtime_only",
        "trusted",
        "uncontracted",
        "failed",
        "unknown",
        "unsupported",
        "error",
    }
    assert payload["summary"]["total"] == 1
    assert build_report_dict(result, view="unsatisfied")["obligations"] == []


def test_human_and_sarif_rendering_include_failures(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE, options={"status_map": {"app.double": "failed"}})
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    human = render_human(result, view="unsatisfied")
    assert "FAIL" in human
    assert "app.double:contract" in human
    assert "failed" in human
    sarif = json.loads(render_sarif(result, view="unsatisfied"))
    assert sarif["version"] == "2.1.0"
    assert sarif["runs"][0]["results"][0]["level"] == "error"
    assert sarif["runs"][0]["results"][0]["properties"]["obligation_id"] == "app.double:contract"


def test_report_json_validates_and_round_trips_structured_diagnostics(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    schema = json.loads((REPO_ROOT / "schemas" / "report.schema.json").read_text(encoding="utf-8"))
    payload = build_report_dict(result, view="all")
    assert schema_errors(payload, schema) == []
    diagnostic = Diagnostic(
        code="MOCK-WITNESS",
        message="counterexample",
        path="app.py",
        line=4,
        column=5,
        function_id="app.double",
        obligation_id="app.double:contract",
        witness={"x": -1},
        details={"stage": "solver"},
    )
    evidence = replace(
        result.evidences[0],
        status=Status.FAILED,
        guarantee_scope=None,
        diagnostics=(diagnostic,),
        attempts=(),
    )
    updated = replace(result, evidences=(evidence,), gate=evaluate_gate((evidence,)))
    enriched = build_report_dict(updated, view="all")
    assert schema_errors(enriched, schema) == []
    rendered = json.loads(render_json(updated, view="all"))
    assert rendered["obligations"][0]["diagnostics"][0]["witness"] == {"x": -1}
    assert rendered["obligations"][0]["diagnostics"][0]["details"] == {"stage": "solver"}


def test_report_output_file_leaves_stdout_empty(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    output = tmp_path / "report.json"
    code, out, _ = run_cli("verify", str(root), "--fresh", "--format", "json", "--all", "--output", str(output))
    assert code == 0
    assert out == ""
    assert json.loads(output.read_text(encoding="utf-8"))["passed"] is True
