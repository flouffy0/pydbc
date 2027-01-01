"""Tests for installed adapter console entry points."""

from __future__ import annotations

import shutil
import subprocess
import sys
from importlib.metadata import entry_points
from typing import TYPE_CHECKING

import pytest

from pyprove.protocol import describe_adapter

if TYPE_CHECKING:
    from pathlib import Path

EXPECTED_ENTRY_POINTS = {
    "pyprove-adapter-mock": "pyprove.adapters.mock:main",
    "pyprove-adapter-crosshair": "pyprove.adapters.crosshair:main",
    "pyprove-adapter-esbmc": "pyprove.adapters.esbmc:main",
    "pyprove-adapter-touchstone": "pyprove.adapters.touchstone:main",
    "pyprove-adapter-nagini": "pyprove.adapters.nagini:main",
}


def test_adapter_console_scripts_are_registered() -> None:
    scripts = {item.name: item.value for item in entry_points(group="console_scripts")}
    for name, value in EXPECTED_ENTRY_POINTS.items():
        assert scripts.get(name) == value


@pytest.mark.parametrize(
    ("entry_point", "adapter_id"),
    [
        ("pyprove-adapter-mock", "mock"),
        ("pyprove-adapter-crosshair", "crosshair"),
        ("pyprove-adapter-esbmc", "esbmc"),
        ("pyprove-adapter-touchstone", "touchstone"),
        ("pyprove-adapter-nagini", "nagini"),
    ],
)
def test_adapter_entry_points_describe_without_backends(tmp_path: Path, entry_point: str, adapter_id: str) -> None:
    executable = shutil.which(entry_point)
    assert executable is not None, entry_point
    descriptor = describe_adapter((executable,), tmp_path, timeout_ms=5000)
    assert descriptor.adapter_id == adapter_id


def test_importing_pyprove_does_not_import_adapters() -> None:
    code = (
        "import json, sys\n"
        "import pyprove\n"
        "import pyprove.cli\n"
        "loaded = sorted(n for n in sys.modules if n == 'pyprove.adapters' or n.startswith('pyprove.adapters.'))\n"
        "print(json.dumps(loaded))\n"
    )
    completed = subprocess.run([sys.executable, "-c", code], text=True, capture_output=True, check=False)
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "[]"
