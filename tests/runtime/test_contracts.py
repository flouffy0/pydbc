"""Tests for the runtime contract decorators."""

from __future__ import annotations

import inspect
import subprocess
import sys
from typing import TYPE_CHECKING, Any, cast

import pytest

from pyprove.contracts import CONTRACT_ATTR, ensures, get_contracts, requires

if TYPE_CHECKING:
    from pathlib import Path


def test_decorator_returns_the_original_function_object() -> None:
    def raw(x: int) -> int:
        return x

    decorated = requires("x >= 0")(ensures("result >= x")(raw))
    assert decorated is raw
    assert decorated.__name__ == "raw"
    assert inspect.signature(decorated) == inspect.signature(raw)


def test_contract_strings_are_stored_and_never_evaluated() -> None:
    calls: list[str] = []

    @requires("__import__('does_not_exist')")
    def probe(x: int) -> int:
        calls.append("called")
        return x

    bundle = get_contracts(probe)
    assert len(bundle.clauses) == 1
    assert bundle.clauses[0].kind == "requires"
    assert bundle.clauses[0].expression == "__import__('does_not_exist')"
    assert probe(3) == 3
    assert calls == ["called"]


def test_multiple_clauses_are_kept_with_kind_ordinals() -> None:
    @requires("x >= 0")
    @requires("x < 10")
    @ensures("result >= 0")
    def probe(x: int) -> int:
        return x

    bundle = get_contracts(probe)
    kinds = [(clause.kind, clause.ordinal) for clause in bundle.clauses]
    assert sorted(kinds) == [("ensures", 0), ("requires", 0), ("requires", 1)]
    assert all(isinstance(clause.expression, str) for clause in bundle.clauses)


def test_requires_rejects_non_string_and_empty_expressions() -> None:
    with pytest.raises(TypeError):
        requires(cast("Any", 123))
    with pytest.raises(ValueError, match="must not be empty"):
        requires("   ")


def test_runtime_import_does_not_pull_orchestrator_or_backends() -> None:
    saved = {name: module for name, module in sys.modules.items() if name == "pyprove" or name.startswith("pyprove.")}
    try:
        for name in list(saved):
            del sys.modules[name]
        import pyprove  # noqa: PLC0415 - deliberately imports after clearing sys.modules

        @pyprove.requires("x >= 0")
        def probe(x: int) -> int:
            return x

        probe(1)
        forbidden = (
            "pyprove.cli",
            "pyprove.protocol",
            "pyprove.cache",
            "pyprove.verify",
            "pyprove.preflight",
            "pyprove.rules",
            "pyprove.adapters",
        )
        assert not any(name in sys.modules for name in forbidden)
        assert not any(name.startswith("pyprove.adapters.") for name in sys.modules)
        assert hasattr(probe, CONTRACT_ATTR)
    finally:
        for name in list(sys.modules):
            if name == "pyprove" or name.startswith("pyprove."):
                del sys.modules[name]
        sys.modules.update(saved)


def test_decorator_works_under_python_optimized_mode(tmp_path: Path) -> None:
    script = tmp_path / "probe.py"
    script.write_text(
        "from pyprove import requires\n"
        "@requires('x >= 0')\n"
        "def double(x: int) -> int:\n"
        "    return 2 * x\n"
        "assert double(3) == 6\n"
        "print(double.__pyprove__.clauses[0].expression)\n",
        encoding="utf-8",
    )
    completed = subprocess.run([sys.executable, "-O", str(script)], text=True, capture_output=True, check=False)
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "x >= 0"
