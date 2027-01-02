"""pyprove doctor checks."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.conftest import run_cli, write_project

if TYPE_CHECKING:
    from pathlib import Path

SOURCE = "from pyprove import pyprove, requires\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x\n"


def test_doctor_reports_healthy_mock_and_unhealthy_missing_command(tmp_path: Path) -> None:
    root = write_project(tmp_path / "ok", SOURCE)
    code, out, err = run_cli("doctor", str(root))
    assert code == 0, (out, err)
    assert "backend" in out.lower()
    bad = write_project(tmp_path / "bad", SOURCE)
    text = (bad / "pyproject.toml").read_text(encoding="utf-8")
    (bad / "pyproject.toml").write_text(text.replace("pyprove_adapter_mock.py", "missing_adapter.py"), encoding="utf-8")
    code2, out2, _err2 = run_cli("doctor", str(bad))
    assert code2 == 1
    assert "missing_adapter.py" in out2 + _err2
