"""Tests for opt-in v2 runtime contract evaluation."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest

from pyprove import pyprove, requires
from pyprove.runtime import ContractEvaluationError, ContractViolation, check_contracts, evaluate_contract_expression

if TYPE_CHECKING:
    from pathlib import Path


def _write_module(tmp_path: Path, body: str) -> Any:  # noqa: ANN401 - loaded fixture module
    path = tmp_path / "runtime_fixture.py"
    path.write_text(body, encoding="utf-8")
    import importlib.util  # noqa: PLC0415 - isolates each runtime fixture module

    spec = importlib.util.spec_from_file_location("runtime_fixture", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_check_contracts_enforces_requires_and_ensures(tmp_path: Path) -> None:
    module = _write_module(
        tmp_path,
        "from pyprove import ensures, pyprove, requires, result\n"
        "calls = []\n"
        "@pyprove\n"
        "def increment(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    ensures(lambda: result() == x + 1)\n"
        "    calls.append(x)\n"
        "    return x + 1\n",
    )
    increment = module.increment
    assert check_contracts(increment, 4) == 5
    assert module.calls == [4]
    with pytest.raises(ContractViolation, match="requires"):
        check_contracts(increment, -1)
    assert module.calls == [4]


def test_check_contracts_supports_old_and_safe_builtins(tmp_path: Path) -> None:
    module = _write_module(
        tmp_path,
        "from pyprove import ensures, pyprove, requires, result\n"
        "@pyprove\n"
        "def increment(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    ensures(lambda: result() == min(old(x) + 1, abs(-10)))\n"
        "    return x + 1\n",
    )
    assert check_contracts(module.increment, 4) == 5


def test_check_contracts_raises_on_false_ensure(tmp_path: Path) -> None:
    module = _write_module(
        tmp_path,
        "from pyprove import ensures, pyprove, result\n"
        "@pyprove\n"
        "def identity(x: int) -> int:\n"
        "    ensures(lambda: result() > x)\n"
        "    return x\n",
    )
    with pytest.raises(ContractViolation, match="ensures"):
        check_contracts(module.identity, 0)


def test_check_contracts_supports_bounded_quantifiers_and_vacuous_truth(tmp_path: Path) -> None:
    module = _write_module(
        tmp_path,
        "from pyprove import ensures, exists, forall, pyprove, requires, result\n"
        "@pyprove\n"
        "def bounded(n: int) -> int:\n"
        "    requires(lambda: n >= 0)\n"
        "    requires(lambda: forall(range(n), lambda i: i >= 0))\n"
        "    ensures(lambda: forall(range(0), lambda i: i >= 0))\n"
        "    ensures(lambda: result() == n)\n"
        "    return n\n"
        "@pyprove\n"
        "def missing(n: int) -> int:\n"
        "    requires(lambda: exists(range(n), lambda i: i >= n))\n"
        "    return n\n",
    )
    assert check_contracts(module.bounded, 0) == 0
    assert check_contracts(module.bounded, 3) == 3
    with pytest.raises(ContractViolation, match="requires"):
        check_contracts(module.missing, 2)


def test_check_contracts_typed_literals_and_type_errors(tmp_path: Path) -> None:
    module = _write_module(
        tmp_path,
        "from pyprove import ensures, pyprove, requires, result, typed\n"
        "@pyprove\n"
        "def ok(x: int) -> int:\n"
        "    requires(lambda: typed(x, int) >= 0)\n"
        "    ensures(lambda: result() == typed(x, int))\n"
        "    return x\n"
        "@pyprove\n"
        "def bad(x: int) -> int:\n"
        "    requires(lambda: typed(True, int))\n"
        "    return x\n",
    )
    assert check_contracts(module.ok, 2) == 2
    with pytest.raises(ContractEvaluationError, match="not int"):
        check_contracts(module.bad, 2)


def test_check_contracts_fails_closed_on_type_domains(tmp_path: Path) -> None:
    module = _write_module(
        tmp_path,
        "from pyprove import forall, pyprove, requires\n"
        "@pyprove\n"
        "def bad(n: int) -> int:\n"
        "    requires(lambda: forall(int, lambda i: i >= 0))\n"
        "    return n\n",
    )
    with pytest.raises(ContractEvaluationError, match="type domain"):
        check_contracts(module.bad, 2)


def test_check_contracts_fails_closed_on_loop_contracts(tmp_path: Path) -> None:
    module = _write_module(
        tmp_path,
        "from pyprove import ensures, invariant, pyprove, requires, result, variant\n"
        "@pyprove\n"
        "def loop(n: int) -> int:\n"
        "    requires(lambda: n >= 0)\n"
        "    ensures(lambda: result() == n)\n"
        "    i = 0\n"
        "    while i < n:\n"
        "        invariant(lambda: 0 <= i <= n)\n"
        "        variant(lambda: n - i)\n"
        "        i += 1\n"
        "    return i\n",
    )
    with pytest.raises(ContractEvaluationError, match="loop invariants"):
        check_contracts(module.loop, 2)


def test_check_contracts_fails_closed_on_heap_and_methods(tmp_path: Path) -> None:
    module = _write_module(
        tmp_path,
        "from pyprove import ensures, pyprove, requires, result\n"
        "@pyprove\n"
        "class Counter:\n"
        "    def __init__(self, value: int) -> None:\n"
        "        self.value = value\n"
        "    def get(self) -> int:\n"
        "        requires(lambda: True)\n"
        "        ensures(lambda: result() >= 0)\n"
        "        return self.value\n",
    )
    counter = module.Counter(2)
    with pytest.raises(ContractEvaluationError, match="method/class"):
        check_contracts(counter.get)


def test_check_contracts_rejects_unknown_names_and_dynamic_calls(tmp_path: Path) -> None:
    marker = tmp_path / "marker"
    module = _write_module(
        tmp_path,
        "from pyprove import pyprove, requires\n"
        "def dangerous(value: int) -> bool:\n"
        "    return True\n"
        "@pyprove\n"
        "def via_global(x: int) -> int:\n"
        "    requires(lambda: dangerous(x))\n"
        "    return x\n"
        "@pyprove\n"
        "def via_import(x: int) -> int:\n"
        "    requires(lambda: __import__('pathlib').Path('marker').write_text('owned'))\n"
        "    return x\n",
    )
    with pytest.raises(ContractEvaluationError):
        check_contracts(module.via_global, 1)
    with pytest.raises(ContractEvaluationError):
        check_contracts(module.via_import, 1)
    assert not marker.exists()


def test_check_contracts_rejects_result_in_requires_and_old_in_requires(tmp_path: Path) -> None:
    module = _write_module(
        tmp_path,
        "from pyprove import old, pyprove, requires, result\n"
        "@pyprove\n"
        "def bad_result(x: int) -> int:\n"
        "    requires(lambda: result() >= 0)\n"
        "    return x\n"
        "@pyprove\n"
        "def bad_old(x: int) -> int:\n"
        "    requires(lambda: old(x) >= 0)\n"
        "    return x\n",
    )
    with pytest.raises(ContractEvaluationError):
        check_contracts(module.bad_result, 1)
    with pytest.raises(ContractEvaluationError):
        check_contracts(module.bad_old, 1)


def test_check_contracts_rejects_invalid_arithmetic_without_escaping(tmp_path: Path) -> None:
    module = _write_module(
        tmp_path,
        "from pyprove import ensures, pyprove, result\n"
        "@pyprove\n"
        "def bad(x: int) -> int:\n"
        "    ensures(lambda: result() == result() // 0)\n"
        "    return x\n",
    )
    with pytest.raises(ContractEvaluationError):
        check_contracts(module.bad, 1)


def test_evaluate_contract_expression_supports_bounded_quantifiers() -> None:
    value = evaluate_contract_expression(
        "forall(range(n), lambda i: values[i] >= 0)",
        params=("n", "values"),
        values={"n": 2, "values": [1, 2]},
    )
    assert value is True
    assert (
        evaluate_contract_expression(
            "exists(range(n), lambda i: i >= n)",
            params=("n",),
            values={"n": 2},
        )
        is False
    )


def test_normal_call_never_evaluates_contract_lambdas() -> None:
    calls: list[str] = []

    @pyprove
    def sample(x: int) -> int:
        requires(lambda: calls.append("checked") or x > 0)
        return x

    assert sample(1) == 1
    assert calls == []


def test_check_contracts_supports_declared_pure_predicate_calls(tmp_path: Path) -> None:
    module = _write_module(
        tmp_path,
        "from pyprove import ensures, forall, pyprove, requires, result\n"
        "@pyprove(predicate=True)\n"
        "def positive(x: int) -> bool:\n"
        "    return x > 0\n"
        "@pyprove\n"
        "def all_positive(values: list[int], n: int) -> int:\n"
        "    requires(lambda: forall(range(n), lambda i: positive(values[i])))\n"
        "    ensures(lambda: result() == n)\n"
        "    return n\n",
    )
    assert check_contracts(module.all_positive, [1, 2], 2) == 2
    with pytest.raises(ContractViolation, match="requires"):
        check_contracts(module.all_positive, [1, -2], 2)
