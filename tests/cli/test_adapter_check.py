"""Adapter conformance CLI."""

from __future__ import annotations

import sys

from tests.conftest import MOCK_ADAPTER, run_cli


def test_adapter_check_accepts_mock_and_rejects_missing_command() -> None:
    code, out, err = run_cli("adapter", "check", sys.executable, str(MOCK_ADAPTER))
    assert code == 0, (out, err)
    assert "mock" in out
    code2, _, err2 = run_cli("adapter", "check", "/nonexistent/pyprove-adapter")
    assert code2 == 1
    assert "PYPROVE-ADAPTER-CHECK" in err2
