"""Tests for verification rules, baselines, retirement and vacuity."""

from __future__ import annotations

import json
from datetime import date
from typing import TYPE_CHECKING

import pytest
from tests.conftest import run_cli, write_project

from pyprove.config import load_config
from pyprove.diagnostics import Diagnostic
from pyprove.diff import diff_manifests, load_manifest_functions, parse_approvals, weakening_diagnostics
from pyprove.errors import ConfigError
from pyprove.extract import extract_project
from pyprove.manifest import build_manifest
from pyprove.policy import apply_baseline, parse_baseline
from pyprove.retirement import parse_retirement, validate_retirement
from pyprove.rules import effective_rules, path_matches
from pyprove.vacuity import run_mutation_probe, spec_strength_diagnostics
from pyprove.verify import VerifyOptions, run_verify

if TYPE_CHECKING:
    from pathlib import Path

PROTECTED = "from pyprove import pyprove, requires\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    return 2 * x\n"


def _protected_extra() -> str:
    return (
        "[tool.pyprove.rules]\n"
        'unproved = "warn"\n\n'
        "[[tool.pyprove.overrides]]\n"
        'include = ["app.py"]\n'
        "[tool.pyprove.overrides.rules]\n"
        'uncontracted = "error"\n'
        'unproved = "error"\n'
    )


def test_rules_pass_for_proved_protected_fixture(tmp_path: Path) -> None:
    root = write_project(tmp_path, PROTECTED, extra=_protected_extra())
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    assert result.passed is True
    assert result.rules.diagnostics == ()


def test_unproved_status_rule_emits_error_in_protected_module(tmp_path: Path) -> None:
    root = write_project(
        tmp_path,
        PROTECTED,
        options={"status_map": {"app.double": "failed"}},
        extra=_protected_extra(),
    )
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    assert result.passed is False
    codes = {(diagnostic.code, diagnostic.severity) for diagnostic in result.rules.diagnostics}
    assert ("PYPROVE-RULE-FAILED", "error") in codes


def test_uncontracted_rule_emits_error_and_zero_obligations_fails(tmp_path: Path) -> None:
    source = "def plain(x: int) -> int:\n    return x\n"
    root = write_project(tmp_path, source, extra=_protected_extra())
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    codes = {diagnostic.code for diagnostic in result.rules.diagnostics}
    assert "PYPROVE-RULE-UNCONTRACTED" in codes
    assert "PYPROVE-RULE-ZERO-OBLIGATIONS" in codes
    assert result.gate.passed is False


def test_zero_scope_override_fails_closed(tmp_path: Path) -> None:
    root = write_project(
        tmp_path,
        PROTECTED,
        extra=(
            "[[tool.pyprove.overrides]]\n"
            'include = ["does_not_exist.py"]\n'
            "[tool.pyprove.overrides.rules]\n"
            'unproved = "error"\n'
        ),
    )
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    codes = {diagnostic.code for diagnostic in result.rules.diagnostics}
    assert "PYPROVE-RULE-ZERO-SCOPE" in codes
    assert result.passed is False


def test_override_precedence_and_exclude(tmp_path: Path) -> None:
    extra = (
        "[tool.pyprove.rules]\n"
        'unproved = "ignore"\n\n'
        "[[tool.pyprove.overrides]]\n"
        'include = ["app.py"]\n'
        "[tool.pyprove.overrides.rules]\n"
        'unproved = "warn"\n\n'
        "[[tool.pyprove.overrides]]\n"
        'include = ["app.py"]\n'
        'exclude = ["other.py"]\n'
        "[tool.pyprove.overrides.rules]\n"
        'unproved = "error"\n'
    )
    root = write_project(tmp_path, PROTECTED, extra=extra)
    config = load_config(root, env={})
    assert effective_rules(config, "app.py")["unproved"] == "error"
    assert effective_rules(config, "other.py")["unproved"] == "ignore"
    assert path_matches("src/a/b.py", "src/**")
    assert not path_matches("srcx/a.py", "src/**")


def test_rules_can_disable_a_specific_status(tmp_path: Path) -> None:
    extra = (
        "[[tool.pyprove.overrides]]\n"
        'include = ["app.py"]\n'
        "[tool.pyprove.overrides.rules]\n"
        'unproved = "error"\n'
        'failed = "warn"\n'
    )
    root = write_project(tmp_path, PROTECTED, options={"status_map": {"app.double": "failed"}}, extra=extra)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    failed_diagnostics = [
        diagnostic for diagnostic in result.rules.diagnostics if diagnostic.code == "PYPROVE-RULE-FAILED"
    ]
    assert failed_diagnostics
    assert failed_diagnostics[0].severity == "warn"


def test_baseline_suppresses_active_entries_and_rejects_expired() -> None:
    raw = {
        "schema": "pyprove.baseline.v1",
        "entries": [
            {
                "code": "PYPROVE-RULE-UNPROVED",
                "path": "app.py",
                "owner": "alice",
                "expires": "2027-01-31",
                "reason": "legacy",
            }
        ],
    }
    entries = parse_baseline(raw)
    diagnostic = Diagnostic(code="PYPROVE-RULE-UNPROVED", message="not proved", path="app.py", line=1)
    remaining, suppressed = apply_baseline([diagnostic], entries, date(2026, 12, 31))
    assert remaining == []
    assert suppressed == [diagnostic]
    remaining, suppressed = apply_baseline([diagnostic], entries, date(2027, 2, 1))
    assert suppressed == []
    assert [item.code for item in remaining] == ["PYPROVE-BASELINE-EXPIRED", "PYPROVE-RULE-UNPROVED"]
    with pytest.raises(ConfigError):
        parse_baseline({"schema": "pyprove.baseline.v1", "entries": [{"code": "x", "path": "app.py"}]})


def test_baseline_file_integration_uses_fixed_today(tmp_path: Path) -> None:
    root = write_project(
        tmp_path, PROTECTED, options={"status_map": {"app.double": "failed"}}, extra=_protected_extra()
    )
    baseline = {
        "schema": "pyprove.baseline.v1",
        "entries": [
            {
                "code": "PYPROVE-RULE-FAILED",
                "path": "app.py",
                "owner": "alice",
                "expires": "2099-01-01",
                "reason": "legacy",
            }
        ],
    }
    (root / "baseline.json").write_text(json.dumps(baseline), encoding="utf-8")
    (root / "pyproject.toml").write_text(
        (root / "pyproject.toml")
        .read_text(encoding="utf-8")
        .replace('paths = ["."]', 'paths = ["."]\nbaseline = "baseline.json"'),
        encoding="utf-8",
    )
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, today=date(2026, 12, 31)))
    assert not any(diagnostic.code == "PYPROVE-RULE-FAILED" for diagnostic in result.rules.diagnostics)
    assert result.baseline_suppressed
    assert result.gate.passed is False


def test_diff_detects_weakening_strengthening_and_approval(tmp_path: Path) -> None:
    old_root = tmp_path / "old"
    new_root = tmp_path / "new"
    old_root.mkdir()
    new_root.mkdir()
    old_root.joinpath("app.py").write_text(
        "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= x)\n    return x\n",
        encoding="utf-8",
    )
    new_root.joinpath("app.py").write_text(
        "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef f(x: int) -> int:\n    ensures(lambda: result() >= x)\n    return x\n",
        encoding="utf-8",
    )
    old_functions = build_manifest(extract_project(old_root)).functions
    new_functions = build_manifest(extract_project(new_root)).functions
    changes = diff_manifests(old_functions, new_functions)
    assert any(change.kind == "requires_removed" and change.weakening for change in changes)
    diagnostics = weakening_diagnostics(changes, set())
    assert any(diagnostic.code == "PYPROVE-CONTRACT-WEAKENED" for diagnostic in diagnostics)
    assert weakening_diagnostics(changes, {"app.f"}) == ()
    approvals = parse_approvals(
        {
            "schema": "pyprove.approvals.v1",
            "approvals": [{"function_id": "app.f", "owner": "alice", "reason": "reviewed"}],
        }
    )
    assert "app.f" in approvals


def test_vacuity_rejects_false_requires_trivial_ensures_and_contradiction(tmp_path: Path) -> None:
    source = "from pyprove import ensures, pyprove, requires\n\n@pyprove\ndef false_pre(x: int) -> int:\n    requires(lambda: False)\n    return x\n\n@pyprove\ndef true_post(x: int) -> int:\n    ensures(lambda: True)\n    return x\n\n@pyprove\ndef contradiction(x: int) -> int:\n    requires(lambda: x > 0 and x < 0)\n    return x\n"
    root = write_project(tmp_path, source)
    manifest = build_manifest(extract_project(root))
    codes = {diagnostic.code for diagnostic in spec_strength_diagnostics(manifest)}
    assert {
        "PYPROVE-VACUITY-FALSE-REQUIRES",
        "PYPROVE-VACUITY-TRIVIAL-ENSURES",
        "PYPROVE-VACUITY-CONTRADICTION",
    } <= codes


def test_mutation_probe_reports_caught_and_uncaught_mutants() -> None:
    results = run_mutation_probe({"good": "return x + 1", "bad": "return x"}, lambda name, _source: name == "good")
    assert [result.caught for result in results] == [False, True]
    assert results[0].name == "bad"


def test_retirement_record_requires_all_evidence_and_approval(tmp_path: Path) -> None:
    valid = {
        "schema": "pyprove.retirement.v1",
        "test_nodeid": "tests/test_app.py::test_double",
        "obligation_ids": ["app.double:contract"],
        "proof_evidence": ["report.json"],
        "vacuity_evidence": ["vacuity.json"],
        "mutation_evidence": ["mutation.json"],
        "owner": "alice",
        "approved": True,
    }
    record = parse_retirement(valid)
    assert validate_retirement(record) == ()
    invalid = dict(valid)
    invalid["approved"] = False
    invalid["proof_evidence"] = []
    diagnostics = validate_retirement(parse_retirement(invalid))
    assert {diagnostic.code for diagnostic in diagnostics} >= {
        "PYPROVE-RETIREMENT-UNAPPROVED",
        "PYPROVE-RETIREMENT-MISSING-PROOF",
    }
    record_path = tmp_path / "retirement.json"
    record_path.write_text(json.dumps(valid), encoding="utf-8")
    code, out, _ = run_cli("retirement", "validate", str(record_path), "--format", "json")
    assert code == 0
    assert json.loads(out)["ok"] is True


def test_diff_rejects_v1_manifest_with_migration_diagnostic(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.v1.json"
    manifest.write_text(json.dumps({"schema": "pyprove.manifest.v1", "functions": []}), encoding="utf-8")
    with pytest.raises(ConfigError) as exc:
        load_manifest_functions(manifest)
    assert exc.value.code == "PYPROVE-MIGRATION-V1"
