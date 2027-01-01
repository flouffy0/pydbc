"""Tests for adapter conformance checks."""

from __future__ import annotations

from pathlib import Path

import pytest
from tests.conformance.conformance import check_adapter, make_project
from tests.conftest import MOCK_ADAPTER

from pyprove.errors import ProtocolError
from pyprove.protocol import describe_adapter

MOCK = ("{python}", str(MOCK_ADAPTER))
CROSSHAIR = (
    "{python}",
    str(Path(__file__).resolve().parents[2] / "adapters" / "crosshair" / "pyprove_adapter_crosshair.py"),
)
ESBMC = ("{python}", str(Path(__file__).resolve().parents[2] / "adapters" / "esbmc" / "pyprove_adapter_esbmc.py"))


def test_mock_adapter_passes_conformance(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    descriptor = check_adapter(MOCK, root, "mock")
    assert descriptor.adapter_id == "mock"


def test_crosshair_adapter_passes_conformance_and_never_proved(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    tool = tmp_path / "fake_crosshair.py"
    tool.write_text("import sys\nprint('counterexample: x=-1')\nsys.exit(1)\n", encoding="utf-8")
    descriptor = check_adapter(CROSSHAIR, root, "crosshair", {"crosshair_command": ["{python}", str(tool)]})
    assert descriptor.backend("crosshair").proof_strength == "none"


def test_esbmc_adapter_passes_conformance_as_bounded(tmp_path: Path) -> None:
    root = make_project(tmp_path)
    tool = tmp_path / "fake_esbmc.py"
    tool.write_text("print('VERIFICATION SUCCESSFUL')\n", encoding="utf-8")
    descriptor = check_adapter(ESBMC, root, "esbmc", {"esbmc_command": ["{python}", str(tool)]})
    assert descriptor.backend("esbmc").proof_strength == "bounded"


def test_conformance_rejects_missing_capabilities(tmp_path: Path) -> None:
    script = tmp_path / "bad_adapter.py"
    script.write_text("print('not json')\n", encoding="utf-8")
    with pytest.raises(ProtocolError):
        describe_adapter(("python", str(script)), tmp_path, timeout_ms=2000)
