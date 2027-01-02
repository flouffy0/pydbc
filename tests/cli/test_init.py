"""pyprove init scaffolding."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.conftest import run_cli

from pyprove.extract import extract_project

if TYPE_CHECKING:
    from pathlib import Path


def test_init_scaffolds_extractable_project_and_refuses_overwrite(tmp_path: Path) -> None:
    root = tmp_path / "fresh"
    code, _out, err = run_cli("init", str(root))
    assert code == 0, err
    assert (root / "pyproject.toml").is_file()
    assert (root / "app.py").is_file()
    result = extract_project(root)
    assert result.has_errors is False
    assert result.functions[0].has_contracts is True
    code2, _, err2 = run_cli("init", str(root))
    assert code2 == 2
    assert "PYPROVE-INIT-EXISTS" in err2
