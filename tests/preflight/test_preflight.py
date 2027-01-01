"""Tests for ruff and ty preflight checks."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from tests.conftest import write_project

from pyprove.config import load_config
from pyprove.extract import extract_project
from pyprove.manifest import build_manifest
from pyprove.preflight import run_preflight

if TYPE_CHECKING:
    from pathlib import Path

SOURCE = "from pyprove import pyprove, requires\n\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    return 2 * x\n"


def test_valid_contract_passes_ty_and_ruff_preflight(tmp_path: Path) -> None:
    root = write_project(
        tmp_path,
        SOURCE,
        preflight=True,
        ty_command=["ty", "check", "--python", sys.executable],
        ruff_command=["ruff", "check"],
    )
    config = load_config(root)
    manifest = build_manifest(extract_project(root))
    result = run_preflight(manifest, config)
    assert result.ok is True, result.diagnostics
    assert "ty=" in result.version
    assert "ruff=" in result.version


def test_ill_typed_generated_predicate_fails_ty_preflight(tmp_path: Path) -> None:
    source = "from pyprove import pyprove, requires\n\n\n@pyprove\ndef bad(x: int) -> int:\n    requires(lambda: abs(x))\n    return x\n"
    root = write_project(
        tmp_path,
        source,
        preflight=True,
        ty_command=["ty", "check", "--python", sys.executable],
        ruff_command=["ruff", "check"],
    )
    config = load_config(root)
    manifest = build_manifest(extract_project(root))
    result = run_preflight(manifest, config)
    assert result.ok is False
    assert any(diagnostic.code == "PYPROVE-PREFLIGHT-TY-FAIL" for diagnostic in result.diagnostics)
