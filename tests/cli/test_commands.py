"""Tests for diff and retirement CLI commands."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.conftest import run_cli, write_project

from pyprove import __version__

if TYPE_CHECKING:
    from pathlib import Path

BEFORE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= x)\n    return 2 * x\n"
AFTER = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef double(x: int) -> int:\n    ensures(lambda: result() >= x)\n    return 2 * x\n"


def test_version_flag() -> None:
    code, out, err = run_cli("--version")
    assert code == 0
    assert out.strip() == f"pyprove {__version__}"
    assert err == ""


def test_diff_cli_reports_weakening_and_honors_approval(tmp_path: Path) -> None:
    root = write_project(tmp_path, BEFORE)
    base = tmp_path / "base.json"
    manifest_code, _, manifest_err = run_cli("manifest", str(root), "--format", "json", "--output", str(base))
    assert manifest_code == 0, manifest_err
    (root / "app.py").write_text(AFTER, encoding="utf-8")
    code, out, _ = run_cli("diff", str(root), "--base", str(base), "--format", "json")
    assert code == 1
    payload = json.loads(out)
    assert payload["ok"] is False
    assert payload["weakening"][0]["code"] == "PYPROVE-CONTRACT-WEAKENED"
    approvals = tmp_path / "approvals.json"
    approvals.write_text(
        json.dumps(
            {
                "schema": "pyprove.approvals.v1",
                "approvals": [{"function_id": "app.double", "owner": "alice", "reason": "reviewed"}],
            }
        ),
        encoding="utf-8",
    )
    code, out, _ = run_cli("diff", str(root), "--base", str(base), "--approvals", str(approvals), "--format", "json")
    assert code == 0
    assert json.loads(out)["ok"] is True


def test_manifest_malformed_contract_exits_two(tmp_path: Path) -> None:
    source = "from pyprove import pyprove, requires\n\n@pyprove\ndef bad(x: int) -> int:\n    requires('x >= 0')\n    return x\n"
    root = write_project(tmp_path, source)
    code, out, err = run_cli("manifest", str(root), "--format", "json")
    assert code == 2
    assert out == ""
    assert "PYPROVE-CONTRACT-LAMBDA" in err
