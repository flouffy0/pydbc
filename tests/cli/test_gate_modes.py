"""Gate mode CLI validation."""

from __future__ import annotations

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
