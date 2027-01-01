"""Smoke tests for the public pyprove package surface."""

from __future__ import annotations

import pyprove


def test_package_exposes_version_and_contract_decorators() -> None:
    assert pyprove.__version__ == "0.2.0"
    assert callable(pyprove.requires)
    assert callable(pyprove.ensures)
