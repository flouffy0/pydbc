"""Setup CLI validation errors."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.conftest import run_cli

if TYPE_CHECKING:
    from pathlib import Path


def _root(tmp_path: Path, text: str = '[project]\nname = "demo"\nversion = "0"\n') -> Path:
    root = tmp_path / "project"
    root.mkdir(parents=True)
    (root / "pyproject.toml").write_text(text, encoding="utf-8")
    return root


def test_setup_rejects_unknown_backend_and_unmanaged_config(tmp_path: Path) -> None:
    root = _root(tmp_path)
    code, _, err = run_cli("setup", str(root), "--backend", "unknown")
    assert code == 2 and "PYPROVE-SETUP-BACKEND" in err  # noqa: PT018
    root2 = _root(tmp_path / "b", '[tool.pyprove]\nbackend = "mock"\n')
    code2, _, err2 = run_cli("setup", str(root2), "--backend", "touchstone")
    assert code2 == 2 and "PYPROVE-SETUP-CONFIG" in err2  # noqa: PT018
