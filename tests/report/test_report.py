"""Tests for JSON, human and SARIF verification reports."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from tests.conftest import run_cli, write_project
from tests.schema_validation import schema_errors

from pyprove import __version__, numeric, report
from pyprove.diagnostics import Diagnostic
from pyprove.orchestrate import aggregate_attempts
from pyprove.preflight import PreflightResult
from pyprove.report import (
    build_report_dict,
    render_detailed,
    render_human,
    render_json,
    render_sarif,
    resolve_color,
)
from pyprove.status import Status, evaluate_gate
from pyprove.verify import VerifyOptions, run_verify

if TYPE_CHECKING:
    import pytest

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
        "no_counterexample",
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


class _TtyStream:
    """Minimal stream with configurable isatty result for color tests."""

    def __init__(self, *, tty: bool) -> None:
        """Store the desired isatty value."""
        self.tty = tty

    def isatty(self) -> bool:
        """Return the configured terminal flag."""
        return self.tty


def test_resolve_color_policy() -> None:
    tty = _TtyStream(tty=True)
    pipe = _TtyStream(tty=False)
    assert resolve_color("never", env={"FORCE_COLOR": "1"}, stream=tty) is False
    assert resolve_color("always", env={"NO_COLOR": "1"}, stream=pipe) is True
    assert resolve_color("auto", env={}, stream=pipe) is False
    assert resolve_color("auto", env={}, stream=tty) is True
    assert resolve_color("auto", env={"TERM": "dumb"}, stream=tty) is False
    assert resolve_color("auto", env={"NO_COLOR": "1", "FORCE_COLOR": "1"}, stream=tty) is False
    assert resolve_color("auto", env={"FORCE_COLOR": "1"}, stream=pipe) is True
    assert resolve_color("auto", env={"FORCE_COLOR": "0"}, stream=pipe) is False


def test_detailed_report_explains_failure_with_clauses_hints_and_counters(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE, options={"status_map": {"app.double": "failed"}})
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    human = render_detailed(result, view="unsatisfied")
    assert "pyprove verify [FAIL]" in human
    assert "gate:" in human
    assert "cache: hits=0 fresh=1 adapter_spawns=2" in human
    assert "obligation: app.double:contract" in human
    assert "status: failed" in human
    assert "provenance: fresh" in human
    assert "location: app.py:4:1" in human
    assert "clauses:" in human
    assert "requires app.double:requires:0 at app.py:5:5: x >= 0" in human
    assert "ensures" not in human
    assert "diagnostics:" in human
    assert "[error] MOCK-FAILED: mock counterexample x=0" in human
    assert "function=app.double" in human
    assert "obligation=app.double:contract" in human
    assert "hint:" in human
    assert "rules: ok" in human
    assert "\x1b" not in human
    assert all(ord(character) < 128 for character in human)


def test_detailed_report_renders_witness_details_and_respects_widths(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    long_message = " ".join(["counterexample detail"] * 12)
    diagnostic = Diagnostic(
        code="MOCK-WITNESS",
        message=long_message,
        path="app.py",
        line=4,
        column=5,
        function_id="app.double",
        obligation_id="app.double:contract",
        witness={"x": -1, "expected": "positive"},
        details={"stage": "solver", "candidate": "mock"},
    )
    evidence = replace(result.evidences[0], status=Status.FAILED, guarantee_scope=None, diagnostics=(diagnostic,))
    updated = replace(result, evidences=(evidence,), gate=evaluate_gate((evidence,)))
    rendered: dict[int, str] = {}
    for width in (40, 80, 120):
        human = render_detailed(updated, view="all", width=width)
        rendered[width] = human
        assert max(len(line) for line in human.splitlines()) <= width
        assert "witness:" in human
        assert "details:" in human
        assert "MOCK-WITNESS" in human
        assert all(ord(character) < 128 for character in human)
    assert len(rendered[40].splitlines()) > len(rendered[120].splitlines())


def test_detailed_report_renders_color_only_when_enabled(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE, options={"status_map": {"app.double": "failed"}})
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    plain = render_detailed(result, view="unsatisfied", width=80, color=False)
    colored = render_detailed(result, view="unsatisfied", width=80, color=True)
    assert "\x1b[" not in plain
    assert "\x1b[31m" in colored
    assert "\x1b[0m" in colored
    stripped = re.sub(r"\x1b\[[0-9;]*m", "", colored)
    assert "pyprove verify [FAIL]" in stripped
    assert "status: failed" in stripped
    assert "[error] MOCK-FAILED" in stripped
    assert all(int(code) in {0, 30, 31, 32, 33, 34, 35, 36, 37} for code in re.findall(r"\x1b\[([0-9;]+)m", colored))


def test_detailed_report_multi_backend_attempts_and_conflict(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    record = result.manifest.functions[0]
    good = replace(result.evidences[0], backend_id="primary", attempts=())
    bad = replace(
        good,
        backend_id="secondary",
        status=Status.FAILED,
        guarantee_scope=None,
        diagnostics=(
            Diagnostic(
                code="MOCK-FAILED",
                message="counterexample x=0",
                path="app.py",
                line=4,
                column=1,
                function_id="app.double",
                obligation_id="app.double:contract",
            ),
        ),
    )
    aggregate = aggregate_attempts(record, (good, bad))
    updated = replace(
        result,
        evidences=(aggregate,),
        gate=evaluate_gate((aggregate,)),
        cache_hits=0,
        fresh_obligations=2,
        adapter_spawns=4,
    )
    human = render_detailed(updated, view="all", width=100)
    assert "attempts:" in human
    assert "backend=primary" in human
    assert "backend=secondary" in human
    assert "status=proved" in human
    assert "status=failed" in human
    assert "conflict:" in human
    assert "PYPROVE-BACKEND-CONFLICT" in human
    assert "cache: hits=0 fresh=2 adapter_spawns=4" in human
    assert "hint:" in human


def test_detailed_report_rules_and_preflight_diagnostics(tmp_path: Path) -> None:
    extra = '[tool.pyprove.rules]\nunproved = "error"\n'
    root = write_project(tmp_path, SOURCE, options={"status_map": {"app.double": "failed"}}, extra=extra)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    preflight = PreflightResult(
        ok=False,
        tool="preflight",
        command=(),
        version="ruff=0.17.8; ty=1.5.0",
        diagnostics=(
            Diagnostic(
                code="PYPROVE-PREFLIGHT-TY-FAIL",
                message="ty reported an error",
                path="app.py",
                line=4,
                column=1,
            ),
        ),
    )
    updated = replace(result, preflight=preflight)
    human = render_detailed(updated, view="unsatisfied", width=80)
    assert "PYPROVE-RULE-FAILED" in human
    assert "PYPROVE-PREFLIGHT-TY-FAIL" in human
    assert "preflight: failed" in human
    assert "at app.py:4:1" in human
    assert "fix the reported ruff/ty preflight diagnostic" in human
    assert "hint:" in human


def test_json_and_sarif_reports_expose_counters_without_color(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE, options={"status_map": {"app.double": "failed"}})
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    payload = json.loads(render_json(result, view="all"))
    assert payload["summary"]["cache_hits"] == 0
    assert payload["summary"]["fresh_obligations"] == 1
    assert payload["summary"]["adapter_spawns"] == 2
    first_json = render_json(result, view="all")
    assert first_json == render_json(result, view="all")
    assert "\x1b" not in first_json
    first_sarif = render_sarif(result, view="all")
    assert first_sarif == render_sarif(result, view="all")
    assert "\x1b" not in first_sarif


def test_pytest_human_report_renders_passing_session(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    human = render_human(result, width=80)
    lines = human.splitlines()
    assert "proof session starts" in lines[0]
    assert lines[0].startswith("=")
    assert lines[0].endswith("=")
    assert lines[1].startswith("platform ")
    assert "Python " in lines[1]
    assert f"pyprove {__version__}" in lines[1]
    assert lines[2] == "collected 1 obligation"
    assert lines[3] == ""
    assert lines[4].startswith("app.py .")
    assert lines[4].endswith("[100%]")
    assert "cache: hits=0 fresh=1 adapter_spawns=2" in human
    assert "in " not in lines[-1]
    assert "1 proved" in lines[-1]
    assert "FAILURES" not in human
    assert "short proof summary info" not in human
    assert "\x1b" not in human
    assert all(ord(character) < 128 for character in human)


def test_pytest_human_report_symbols_grouping_and_summary(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    base = result.evidences[0]
    statuses = [
        Status.FAILED,
        Status.ERROR,
        Status.UNSUPPORTED,
        Status.UNKNOWN,
        Status.BOUNDED_PROVED,
        Status.RUNTIME_ONLY,
        Status.TRUSTED,
        Status.UNCONTRACTED,
        Status.PROVED,
    ]
    evidences = tuple(
        replace(
            base,
            obligation_id=f"app.f{index}:contract",
            item_path="app.f",
            status=status,
            guarantee_scope=None if status is not Status.PROVED else base.guarantee_scope,
            diagnostics=(
                Diagnostic(
                    code=f"MOCK-{status.value.upper()}",
                    message=f"{status.value} reason",
                    path="app.py",
                    line=4,
                    column=1,
                    function_id="app.f",
                    obligation_id=f"app.f{index}:contract",
                ),
            ),
        )
        for index, status in enumerate(statuses)
    )
    updated = replace(result, evidences=evidences, gate=evaluate_gate(evidences))
    human = render_human(updated, width=120)
    assert "collected 9 obligations" in human
    assert "app.f FEs?brtu." in human
    assert human.count("short proof summary info") == 1
    assert "FAILED app.f0:contract - failed reason" in human
    assert "ERROR app.f1:contract - error reason" in human
    assert "UNSUPPORTED app.f2:contract - unsupported reason" in human
    assert "UNKNOWN app.f3:contract - unknown reason" in human
    assert "BOUNDED_PROVED app.f4:contract - bounded_proved reason" in human
    assert "RUNTIME_ONLY app.f5:contract - runtime_only reason" in human
    assert "TRUSTED app.f6:contract - trusted reason" in human
    assert "UNCONTRACTED app.f7:contract - uncontracted reason" in human
    final = human.splitlines()[-1]
    assert "1 failed" in final
    assert "1 error" in final
    assert "1 unsupported" in final
    assert "1 unknown" in final
    assert "1 bounded_proved" in final
    assert "1 runtime_only" in final
    assert "1 trusted" in final
    assert "1 uncontracted" in final
    assert "1 proved" in final


def test_pytest_human_report_explains_failure_with_context_witness_and_hints(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    diagnostic = Diagnostic(
        code="MOCK-WITNESS",
        message="counterexample x=-1",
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
    human = render_human(updated, width=80)
    assert "FAILURES" in human
    assert "_ app.double:contract _" in " ".join(human.split())
    assert "failed app.double:contract provenance=fresh" in human
    assert "item: app.double" in human
    assert "location: app.py:4:1" in human
    assert "clauses:" in human
    assert "requires app.double:requires:0 at app.py:5:5: x >= 0" in human
    assert "diagnostics:" in human
    assert "[error] MOCK-WITNESS: counterexample x=-1" in human
    assert 'witness: {"x":-1}' in human
    assert 'details: {"stage":"solver"}' in human
    assert "hint:" in human
    assert "short proof summary info" in human
    assert "FAILED app.double:contract - counterexample x=-1" in human
    assert human.splitlines()[-1].endswith("=")
    assert "1 failed" in human.splitlines()[-1]


def test_pytest_human_report_multi_backend_attempts_and_conflict(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    record = result.manifest.functions[0]
    good = replace(result.evidences[0], backend_id="primary", attempts=())
    bad = replace(
        good,
        backend_id="secondary",
        status=Status.FAILED,
        guarantee_scope=None,
        diagnostics=(
            Diagnostic(
                code="MOCK-FAILED",
                message="counterexample x=0",
                path="app.py",
                line=4,
                column=1,
                function_id="app.double",
                obligation_id="app.double:contract",
            ),
        ),
    )
    aggregate = aggregate_attempts(record, (good, bad))
    updated = replace(
        result,
        evidences=(aggregate,),
        gate=evaluate_gate((aggregate,)),
        cache_hits=0,
        fresh_obligations=2,
        adapter_spawns=4,
    )
    human = render_human(updated, width=100)
    assert "attempts:" in human
    assert "backend=primary" in human
    assert "backend=secondary" in human
    assert "status=proved" in human
    assert "status=failed" in human
    assert "conflict:" in human
    assert "PYPROVE-BACKEND-CONFLICT" in human
    assert "cache: hits=0 fresh=2 adapter_spawns=4" in human
    assert "hint:" in human


def test_pytest_human_report_rules_and_preflight_sections(tmp_path: Path) -> None:
    extra = '[tool.pyprove.rules]\nunproved = "error"\n'
    root = write_project(tmp_path, SOURCE, options={"status_map": {"app.double": "failed"}}, extra=extra)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    preflight = PreflightResult(
        ok=False,
        tool="preflight",
        command=(),
        version="ruff=0.17.8; ty=1.5.0",
        diagnostics=(
            Diagnostic(
                code="PYPROVE-PREFLIGHT-TY-FAIL",
                message="ty reported an error",
                path="app.py",
                line=4,
                column=1,
            ),
        ),
    )
    updated = replace(result, preflight=preflight)
    human = render_human(updated, width=80)
    assert "RULES" in human
    assert "PREFLIGHT" in human
    assert "PYPROVE-RULE-FAILED" in human
    assert "PYPROVE-PREFLIGHT-TY-FAIL" in human
    assert "preflight: failed" in human
    assert "at app.py:4:1" in human
    assert "fix the reported ruff/ty preflight diagnostic" in human
    final = human.splitlines()[-1]
    assert "1 failed" in final
    assert "rules failed" in final
    assert "preflight failed" in final


def test_pytest_human_report_respects_widths_and_color(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    long_message = " ".join(["counterexample detail"] * 12)
    diagnostic = Diagnostic(
        code="MOCK-WITNESS",
        message=long_message,
        path="app.py",
        line=4,
        column=5,
        function_id="app.double",
        obligation_id="app.double:contract",
        witness={"x": -1, "expected": "positive"},
        details={"stage": "solver", "candidate": "mock"},
    )
    evidence = replace(result.evidences[0], status=Status.FAILED, guarantee_scope=None, diagnostics=(diagnostic,))
    updated = replace(result, evidences=(evidence,), gate=evaluate_gate((evidence,)))
    rendered: dict[int, str] = {}
    for width in (40, 80, 120):
        human = render_human(updated, width=width)
        rendered[width] = human
        assert max(len(line) for line in human.splitlines()) <= width
        assert "FAILURES" in human
        assert "proof session starts" in human
        assert all(ord(character) < 128 for character in human)
    assert len(rendered[40].splitlines()) > len(rendered[120].splitlines())
    plain = render_human(updated, width=80, color=False)
    colored = render_human(updated, width=80, color=True)
    assert "\x1b[" not in plain
    assert "\x1b[31m" in colored
    assert "\x1b[0m" in colored
    stripped = re.sub(r"\x1b\[[0-9;]*m", "", colored)
    assert max(len(line) for line in stripped.splitlines()) <= 80
    assert "proof session starts" in stripped
    assert "MOCK-WITNESS" in stripped
    assert all(int(code) in {0, 30, 31, 32, 33, 34, 35, 36, 37} for code in re.findall(r"\x1b\[([0-9;]+)m", colored))


def test_terminal_width_uses_numeric_clamp_int(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[int, int, int]] = []

    def fake(value: int, low: int, high: int) -> int:
        calls.append((value, low, high))
        return 80

    monkeypatch.setattr(numeric, "clamp_int", fake)
    assert report._terminal_width(10) == 80
    assert calls == [(10, 40, 120)]


def test_no_counterexample_is_rendered_honestly(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE, options={"status_map": {"app.double": "no_counterexample"}})
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    payload = json.loads(render_json(result, view="all"))
    assert payload["summary"]["counts"]["no_counterexample"] == 1
    human = render_human(result, width=120)
    assert "no_counterexample" in human
    assert "1 proved" not in human
    sarif = json.loads(render_sarif(result, view="all"))
    assert sarif["runs"][0]["results"][0]["level"] == "note"
