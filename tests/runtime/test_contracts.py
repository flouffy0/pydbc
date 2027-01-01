"""Tests for v2 lazy specification helpers and runtime source metadata."""

from __future__ import annotations

import subprocess
import sys
from typing import TYPE_CHECKING, Any, cast

import pytest

from pyprove import (
    SpecificationUsageError,
    ensures,
    exists,
    forall,
    get_contracts,
    get_pyprove_target,
    iff,
    implies,
    invariant,
    let,
    old,
    pyprove,
    requires,
    result,
    typed,
    variant,
)

if TYPE_CHECKING:
    from pathlib import Path


def test_decorator_returns_the_original_function_object() -> None:
    def raw(x: int) -> int:
        return x

    decorated = pyprove(raw)
    assert decorated is raw
    options = get_pyprove_target(decorated)
    assert options is not None
    assert options.enabled is True


def test_specification_helpers_are_lazy_no_ops() -> None:
    calls: list[str] = []

    @pyprove
    def sample(x: int) -> int:
        requires(lambda: calls.append("requires") or True)
        ensures(lambda: calls.append("ensures") or True)
        invariant(lambda: calls.append("invariant") or True)
        variant(lambda: calls.append("variant") or 1)
        return x

    assert sample(4) == 4
    assert calls == []


def test_string_contracts_are_rejected_in_v2() -> None:
    with pytest.raises(TypeError, match="lazy lambda"):
        requires(cast("Any", "x >= 0"))
    with pytest.raises(TypeError, match="lazy lambda"):
        ensures(cast("Any", "x >= 0"))
    with pytest.raises(TypeError):
        requires(cast("Any", 123))


def test_get_contracts_extracts_v2_source_clauses_without_evaluating_lambdas() -> None:
    @pyprove
    def increment(x: int) -> int:
        requires(lambda: x >= 0)
        ensures(lambda: result() == x + 1)
        return x + 1

    bundle = get_contracts(increment)
    assert [(clause.kind, clause.ordinal, clause.expression) for clause in bundle.clauses] == [
        ("requires", 0, "x >= 0"),
        ("ensures", 0, "result() == x + 1"),
    ]


def test_legacy_string_decorators_fail_at_definition_time() -> None:
    source = "from pyprove import requires\n\n@requires('x >= 0')\ndef probe(x: int) -> int:\n    return x\n"
    namespace: dict[str, Any] = {}
    with pytest.raises(TypeError, match=r"v0\.1"):
        exec(source, namespace)  # noqa: S102 - test fixture source is fixed in this file


def test_runtime_import_does_not_pull_orchestrator_or_backends() -> None:
    saved = {name: module for name, module in sys.modules.items() if name == "pyprove" or name.startswith("pyprove.")}
    try:
        for name in list(saved):
            del sys.modules[name]
        import pyprove as imported  # noqa: PLC0415 - deliberately imports after clearing sys.modules

        @imported.pyprove
        def probe(x: int) -> int:
            imported.requires(lambda: x >= 0)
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
        assert imported.get_pyprove_target(probe) is not None
    finally:
        for name in list(sys.modules):
            if name == "pyprove" or name.startswith("pyprove."):
                del sys.modules[name]
        sys.modules.update(saved)


def test_decorator_and_clauses_work_under_python_optimized_mode(tmp_path: Path) -> None:
    script = tmp_path / "probe.py"
    script.write_text(
        "from pyprove import ensures, pyprove, requires, result\n"
        "@pyprove\n"
        "def double(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    ensures(lambda: result() >= x)\n"
        "    return 2 * x\n"
        "assert double(3) == 6\n"
        "print('ok')\n",
        encoding="utf-8",
    )
    completed = subprocess.run([sys.executable, "-O", str(script)], text=True, capture_output=True, check=False)
    assert completed.returncode == 0, completed.stderr
    assert completed.stdout.strip() == "ok"


@pytest.mark.parametrize(
    "call",
    [
        lambda: forall(range(3), lambda i: i >= 0),
        lambda: exists(range(3), lambda i: i >= 0),
        lambda: implies(True, False),  # noqa: FBT003 - positional spec syntax
        lambda: iff(True, True),  # noqa: FBT003 - positional spec syntax
        lambda: let(0, int, lambda x: x),
        lambda: old(1),
        lambda: typed(0, int),
        result,
    ],
)
def test_expression_helpers_fail_closed_if_evaluated_runtime(call: object) -> None:
    action = cast("Any", call)
    with pytest.raises(SpecificationUsageError):
        action()
