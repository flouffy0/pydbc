"""Tests for pyprove CLI commands and outputs."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

from tests.conftest import run_cli, write_project

from pyprove import __version__

if TYPE_CHECKING:
    from pathlib import Path

SIMPLE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= x)\n    return 2 * x\n"

TWO = SIMPLE + (
    "from pyprove import pyprove\n\n@pyprove\ndef square(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x * x\n"
)


def test_manifest_cli_is_deterministic_json(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE)
    first_code, first_out, first_err = run_cli("manifest", str(root), "--format", "json")
    second_code, second_out, _ = run_cli("manifest", str(root), "--format", "json")
    assert first_code == 0
    assert second_code == 0
    assert first_out == second_out
    assert first_err == ""
    payload = json.loads(first_out)
    assert payload["schema"] == "pyprove.manifest.v2"
    assert payload["functions"][0]["id"] == "app.double"


def test_verify_cli_fresh_and_warm_cache_with_zero_adapter_spawns(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE)
    log = tmp_path / "adapter.log"
    fresh_code, fresh_out, fresh_err = run_cli(
        "verify", str(root), "--fresh", "--format", "json", "--all", env={"PYPROVE_MOCK_LOG": str(log)}
    )
    assert fresh_code == 0, fresh_err
    assert fresh_err == ""
    fresh = json.loads(fresh_out)
    assert fresh["passed"] is True
    assert fresh["summary"]["counts"]["proved"] == 1
    assert fresh["summary"]["cache_hits"] == 0
    assert fresh["summary"]["fresh_obligations"] == 1
    assert fresh["summary"]["adapter_spawns"] == 2
    assert fresh["obligations"][0]["provenance"] == "fresh"
    lines_after_fresh = log.read_text(encoding="utf-8").splitlines()
    assert any('"method": "verify"' in line for line in lines_after_fresh)

    warm_code, warm_out, _ = run_cli(
        "verify", str(root), "--format", "json", "--all", env={"PYPROVE_MOCK_LOG": str(log)}
    )
    assert warm_code == 0
    warm = json.loads(warm_out)
    assert warm["summary"]["cache_hits"] == 1
    assert warm["summary"]["fresh_obligations"] == 0
    assert warm["summary"]["adapter_spawns"] == 0
    assert warm["obligations"][0]["provenance"] == "cache"
    assert log.read_text(encoding="utf-8").splitlines() == lines_after_fresh


def test_verify_default_view_hides_proved(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE)
    code, out, _ = run_cli("verify", str(root), "--fresh", "--format", "json")
    assert code == 0
    payload = json.loads(out)
    assert payload["view"] == "unsatisfied"
    assert payload["obligations"] == []
    assert payload["summary"]["total"] == 1
    assert payload["summary"]["counts"]["proved"] == 1


def test_verify_failed_status_fails_gate_and_metadata_is_preserved(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE, options={"status_map": {"app.double": "failed"}})
    code, out, _ = run_cli("verify", str(root), "--fresh", "--format", "json")
    assert code == 1
    payload = json.loads(out)
    assert payload["passed"] is False
    assert payload["view"] == "unsatisfied"
    evidence = payload["obligations"][0]
    assert evidence["status"] == "failed"
    assert evidence["diagnostics"][0]["code"] == "MOCK-FAILED"


def test_verify_bounded_and_trusted_never_pass_strict_gate(tmp_path: Path) -> None:
    source = "from pyprove import pyprove, requires\n\n@pyprove\ndef bounded(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x\n\n@pyprove\ndef trusted(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x\n"
    root = write_project(
        tmp_path, source, options={"status_map": {"app.bounded": "bounded_proved", "app.trusted": "trusted"}}
    )
    code, out, _ = run_cli("verify", str(root), "--fresh", "--format", "json", "--all")
    assert code == 1
    payload = json.loads(out)
    statuses = {row["obligation_id"]: row["status"] for row in payload["obligations"]}
    assert statuses == {"app.bounded:contract": "bounded_proved", "app.trusted:contract": "trusted"}
    bounded = next(row for row in payload["obligations"] if row["status"] == "bounded_proved")
    assert bounded["bounds"] == {"unwind": 1}


def test_verify_zero_obligations_fails_strict_gate(tmp_path: Path) -> None:
    source = "def plain(x: int) -> int:\n    return x\n"
    root = write_project(tmp_path, source)
    code, out, _ = run_cli("verify", str(root), "--fresh", "--format", "json", "--all")
    assert code == 1
    payload = json.loads(out)
    assert payload["passed"] is False
    assert payload["summary"]["total"] == 0
    assert payload["summary"]["counts"]["proved"] == 0


def test_verify_function_filter_rejects_unknown_and_selects_exact(tmp_path: Path) -> None:
    root = write_project(tmp_path, TWO)
    code, out, _ = run_cli("verify", str(root), "--fresh", "--format", "json", "--all", "--function", "app.square")
    assert code == 0
    payload = json.loads(out)
    assert payload["scope"]["functions"] == ["app.square"]
    assert [row["obligation_id"] for row in payload["obligations"]] == ["app.square:contract"]
    bad_code, _, bad_err = run_cli("verify", str(root), "--function", "app.nope")
    assert bad_code == 2
    assert "available contracted functions" in bad_err


def test_protocol_fault_becomes_error_evidence_and_exit_one(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE, adapter_args=["--fault", "crash"])
    code, out, _ = run_cli("verify", str(root), "--fresh", "--format", "json", "--all")
    assert code == 1
    payload = json.loads(out)
    assert payload["obligations"][0]["status"] == "error"
    assert payload["obligations"][0]["diagnostics"][0]["code"] == "PYPROVE-PROTOCOL-ERROR"


def test_bad_status_token_becomes_error_evidence(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE, adapter_args=["--fault", "bad_status"])
    code, out, _ = run_cli("verify", str(root), "--fresh", "--format", "json", "--all")
    assert code == 1
    payload = json.loads(out)
    assert payload["obligations"][0]["status"] == "error"
    assert "unknown status token" in payload["obligations"][0]["diagnostics"][0]["message"]


def test_unknown_backend_is_exit_two(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE)
    code, out, err = run_cli("verify", str(root), "--backend", "missing")
    assert code == 2
    assert out == ""
    assert "unknown backend" in err


def test_preflight_failure_is_exit_two(tmp_path: Path) -> None:
    source = "from pyprove import pyprove, requires\n\n@pyprove\ndef bad(x: int) -> int:\n    requires(lambda: abs(x))\n    return x\n"
    root = write_project(
        tmp_path,
        source,
        preflight=True,
        ty_command=["ty", "check", "--python", sys.executable],
        ruff_command=["ruff", "check"],
    )
    code, out, err = run_cli("verify", str(root), "--fresh", "--format", "json")
    assert code == 2
    assert out == ""
    assert "PYPROVE-PREFLIGHT" in err or "preflight" in err


def test_verify_sarif_output_is_valid_and_clean(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE, options={"status_map": {"app.double": "failed"}})
    code, out, err = run_cli("verify", str(root), "--fresh", "--format", "sarif")
    assert code == 1
    assert err == ""
    payload = json.loads(out)
    assert payload["version"] == "2.1.0"
    assert payload["runs"][0]["results"]
    assert payload["runs"][0]["tool"]["driver"]["name"] == "pyprove"


def test_verify_color_modes_and_environment_policy(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE, options={"status_map": {"app.double": "failed"}})
    base = ("verify", str(root), "--fresh", "--all", "--format", "human")
    code, always_out, _ = run_cli(*base, "--color", "always")
    assert code == 1
    assert "\x1b[31m" in always_out
    code, never_out, _ = run_cli(*base, "--color", "never", env={"FORCE_COLOR": "1"})
    assert code == 1
    assert "\x1b" not in never_out
    code, auto_pipe_out, _ = run_cli(*base)
    assert code == 1
    assert "\x1b" not in auto_pipe_out
    code, forced_out, _ = run_cli(*base, env={"FORCE_COLOR": "1", "NO_COLOR": ""})
    assert code == 1
    assert "\x1b[31m" in forced_out
    code, no_color_out, _ = run_cli(*base, env={"FORCE_COLOR": "1", "NO_COLOR": "1"})
    assert code == 1
    assert "\x1b" not in no_color_out


def test_verify_human_output_respects_columns_width(tmp_path: Path) -> None:
    root = write_project(
        tmp_path,
        SIMPLE,
        options={"status_map": {"app.double": "failed"}},
    )
    code, out, _ = run_cli("verify", str(root), "--fresh", "--all", "--format", "human", env={"COLUMNS": "40"})
    assert code == 1
    assert "proof session starts" in out
    assert "FAILURES" in out
    assert max(len(line) for line in out.splitlines()) <= 40


def test_bare_pyprove_runs_verify_in_current_directory(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE)
    code, out, err = run_cli(cwd=root)
    assert code == 0, err
    assert err == ""
    assert "proof session starts" in out
    assert "collected 1 obligation" in out
    assert "app.py ." in out
    assert "1 proved" in out


def test_bare_pyprove_accepts_path_options_and_complete_view(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE)
    code, out, err = run_cli(str(root), "--fresh", "--format", "json")
    assert code == 0, err
    payload = json.loads(out)
    assert payload["view"] == "all"
    assert len(payload["obligations"]) == 1
    assert payload["obligations"][0]["provenance"] == "fresh"
    explicit_code, explicit_out, _ = run_cli("verify", str(root), "--fresh", "--format", "json")
    assert explicit_code == 0
    explicit = json.loads(explicit_out)
    assert explicit["view"] == "unsatisfied"
    assert explicit["obligations"] == []


def test_pyprove_format_detailed_keeps_detailed_human_output(tmp_path: Path) -> None:
    root = write_project(tmp_path, SIMPLE)
    human_code, human_out, _ = run_cli(str(root), "--fresh", "--format", "human")
    assert human_code == 0
    assert "proof session starts" in human_out
    assert "obligations: 1 shown of 1" not in human_out
    detailed_code, detailed_out, _ = run_cli(str(root), "--fresh", "--format", "detailed")
    assert detailed_code == 0
    assert "pyprove verify [PASS]" in detailed_out
    assert "gate: require=proved passed=passed total=1 unsatisfied=0" in detailed_out
    assert "obligations: 1 shown of 1" in detailed_out


def test_top_level_help_version_and_subcommands_still_work(tmp_path: Path) -> None:
    help_code, help_out, help_err = run_cli("--help")
    assert help_code == 0
    assert help_err == ""
    assert "without a subcommand" in " ".join(help_out.split())
    for command in ("manifest", "verify", "diff", "retirement"):
        assert command in help_out
    version_code, version_out, version_err = run_cli("--version")
    assert version_code == 0
    assert version_err == ""
    assert version_out.strip() == f"pyprove {__version__}"
    verify_help_code, verify_help_out, _ = run_cli("verify", "--help")
    assert verify_help_code == 0
    assert "detailed" in verify_help_out
    root = write_project(tmp_path, SIMPLE)
    manifest_code, manifest_out, _ = run_cli("manifest", str(root), "--format", "json")
    assert manifest_code == 0
    assert json.loads(manifest_out)["schema"] == "pyprove.manifest.v2"
