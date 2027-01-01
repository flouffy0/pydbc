"""Tests for per-target @pyprove options routing."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.conftest import MOCK_ADAPTER, write_project

from pyprove.status import Status
from pyprove.verify import VerifyOptions, run_verify

if TYPE_CHECKING:
    from pathlib import Path

SOURCE = (
    "from pyprove import ensures, pyprove, requires, result\n"
    "\n"
    "@pyprove(options={'status_map': {'app.tuned': 'failed'}})\n"
    "def tuned(x: int) -> int:\n"
    "    requires(lambda: x >= 0)\n"
    "    ensures(lambda: result() == x)\n"
    "    return x\n"
    "\n"
    "@pyprove\n"
    "def plain(x: int) -> int:\n"
    "    requires(lambda: x >= 0)\n"
    "    ensures(lambda: result() == x)\n"
    "    return x\n"
)


def test_target_options_override_global_backend_options(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE, preflight=False)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    by_id = {evidence.obligation_id: evidence for evidence in result.evidences}
    assert by_id["app.tuned:contract"].status is Status.FAILED
    assert by_id["app.plain:contract"].status is Status.PROVED
    assert by_id["app.tuned:contract"].options == {"status_map": {"app.tuned": "failed"}}
    assert by_id["app.plain:contract"].options == {}


def test_target_backend_override_routes_to_named_backend(tmp_path: Path) -> None:
    source = (
        "from pyprove import ensures, pyprove, requires, result\n"
        "\n"
        "@pyprove(backend='alt', options={'status_map': {'app.routed': 'failed'}})\n"
        "def routed(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    ensures(lambda: result() == x)\n"
        "    return x\n"
        "\n"
        "@pyprove\n"
        "def plain(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    ensures(lambda: result() == x)\n"
        "    return x\n"
    )
    root = write_project(tmp_path, source, preflight=False)
    pyproject = root / "pyproject.toml"
    pyproject.write_text(
        pyproject.read_text(encoding="utf-8")
        + "\n[tool.pyprove.backends.alt]\n"
        + f'command = ["{{python}}", "{MOCK_ADAPTER}", "--backend", "alt"]\n',
        encoding="utf-8",
    )
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    by_id = {evidence.obligation_id: evidence for evidence in result.evidences}
    assert by_id["app.routed:contract"].backend_id == "alt"
    assert by_id["app.routed:contract"].status is Status.FAILED
    assert by_id["app.plain:contract"].backend_id == "mock"
    assert by_id["app.plain:contract"].status is Status.PROVED
