"""Gate mode CLI validation."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.conftest import run_cli, write_project

if TYPE_CHECKING:
    from pathlib import Path

SOURCE = "from pyprove import pyprove, requires\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x\n"


def test_cli_accepts_no_counterexample_and_rejects_unknown(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    code, _, err = run_cli("verify", str(root), "--require", "no-counterexample", "--fresh", "--all")
    assert code == 0, err
    code2, _, err2 = run_cli("verify", str(root), "--require", "bogus")
    assert code2 == 2
    assert "invalid choice" in err2 or "PYPROVE-CONFIG" in err2 or "require" in err2


def test_no_counterexample_gate_uses_real_policy_and_reports_mode(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE, options={"status_map": {"app.f": "no_counterexample"}})
    code, out, err = run_cli(
        "verify", str(root), "--require", "no-counterexample", "--fresh", "--all", "--format", "json"
    )
    assert code == 0, err
    payload = json.loads(out)
    assert payload["require"] == "no-counterexample"
    assert payload["passed"] is True
    assert payload["obligations"][0]["status"] == "no_counterexample"
    assert payload["summary"]["counts"]["no_counterexample"] == 1
    strict_code, strict_out, _strict_err = run_cli(
        "verify", str(root), "--require", "proved", "--fresh", "--all", "--format", "json"
    )
    assert strict_code == 1
    assert json.loads(strict_out)["passed"] is False


def test_no_counterexample_gate_rejects_failed_and_error(tmp_path: Path) -> None:
    for index, status in enumerate(("failed", "error")):
        root = write_project(tmp_path / str(index), SOURCE, options={"status_map": {"app.f": status}})
        code, out, err = run_cli(
            "verify", str(root), "--require", "no-counterexample", "--fresh", "--all", "--format", "json"
        )
        assert code == 1, err
        payload = json.loads(out)
        assert payload["require"] == "no-counterexample"
        assert payload["passed"] is False
        assert payload["obligations"][0]["status"] == status
