"""CrossHair clean exit maps to no_counterexample."""

from __future__ import annotations

import stat
import sys
from typing import TYPE_CHECKING

from pyprove.adapters.crosshair import _verify_one
from pyprove.extract import extract_project
from pyprove.manifest import build_manifest

if TYPE_CHECKING:
    from pathlib import Path

SOURCE = "from pyprove import pyprove, requires, ensures, result\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= 0)\n    return x\n"


def test_crosshair_clean_exit_is_no_counterexample(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text(SOURCE, encoding="utf-8")
    obligation = build_manifest(extract_project(tmp_path)).obligations[0].obligation_dict()
    fake = tmp_path / "crosshair"
    fake.write_text(f"#!{sys.executable}\nraise SystemExit(0)\n", encoding="utf-8")
    fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
    evidence = _verify_one(
        obligation,
        {"project_root": str(tmp_path), "options": {"crosshair_command": [str(fake)]}, "run_dir": str(tmp_path)},
    )
    assert evidence["status"] == "no_counterexample"
    assert evidence["diagnostics"][0]["code"] == "CROSSHAIR-NO-COUNTEREXAMPLE"
