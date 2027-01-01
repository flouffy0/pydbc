"""Tests for adapter harness generation and structural gates."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from tests.conftest import write_project

from pyprove.adapters._harness import HarnessError, build_harness
from pyprove.extract import extract_project
from pyprove.manifest import build_manifest

if TYPE_CHECKING:
    from pathlib import Path


def _obligation(tmp_path: Path, source: str) -> tuple[Path, dict[str, Any]]:
    root = write_project(tmp_path, source)
    manifest = build_manifest(extract_project(root))
    return root, manifest.obligations[0].obligation_dict()


def _source(
    body: str,
    *,
    requires: tuple[str, ...] = (),
    ensures: tuple[str, ...] = ("result() == result()",),
    params: str = "x: int",
    returns: str = "int",
) -> str:
    lines = [
        "from pyprove import ensures, pyprove, requires, result",
        "",
        "@pyprove",
        f"def target({params}) -> {returns}:",
    ]
    lines.extend(f"    requires(lambda: {expression})" for expression in requires)
    lines.extend(f"    ensures(lambda: {expression})" for expression in ensures)
    lines.append(f"    {body}")
    return "\n".join(lines) + "\n"


def test_touchstone_harness_keeps_old_contract_before_function(tmp_path: Path) -> None:
    source = _source(
        "return x + 1",
        requires=("x >= 0",),
        ensures=("result() > old(x)",),
    )
    root, obligation = _obligation(tmp_path, source)
    harness, info = build_harness(obligation, root, mode="touchstone")
    assert info.has_old is True
    assert "old(x)" in harness
    assert "@ensure" in harness


def test_touchstone_float_scope_detects_float_constant_in_contract(tmp_path: Path) -> None:
    source = _source(
        "return x",
        ensures=("result() >= x + 0.5",),
    )
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="touchstone")
    assert info.has_float is True


def test_touchstone_float_scope_detects_true_division(tmp_path: Path) -> None:
    source = _source("return x / 2", params="x: int", returns="float")
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="touchstone")
    assert info.has_true_division is True
    assert info.has_float is True


def test_nagini_arithmetic_gate_allows_positive_literal_floor_and_mod(tmp_path: Path) -> None:
    source = _source("return x // 2 + x % 3")
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is False


def test_nagini_lowers_negative_literal_floor_division(tmp_path: Path) -> None:
    source = _source("return x // -2")
    root, obligation = _obligation(tmp_path, source)
    harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is False
    assert "-x // 2" in harness
    assert "// -2" not in harness


def test_nagini_lowers_negative_literal_modulo(tmp_path: Path) -> None:
    source = _source("return x % -2")
    root, obligation = _obligation(tmp_path, source)
    harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is False
    assert "x + 2 * (-x // 2)" in harness
    assert "% -2" not in harness


def test_nagini_lowers_augmented_negative_literal_operators(tmp_path: Path) -> None:
    source = _source("x //= -2\n    x %= -3\n    return x")
    root, obligation = _obligation(tmp_path, source)
    harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is False
    assert "x = -x // 2" in harness
    assert "x = x + 3 * (-x // 3)" in harness
    assert "//= -2" not in harness
    assert "%= -3" not in harness


def test_nagini_lowers_negative_literal_divisor_in_contracts(tmp_path: Path) -> None:
    source = _source("return x", ensures=("result() == x // -2",))
    root, obligation = _obligation(tmp_path, source)
    harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is False
    assert "-x // 2" in harness
    assert "// -2" not in harness


def test_touchstone_does_not_rewrite_negative_literal_divisor(tmp_path: Path) -> None:
    source = _source("return x // -2")
    root, obligation = _obligation(tmp_path, source)
    harness, _info = build_harness(obligation, root, mode="touchstone")
    assert "x // -2" in harness


def test_nagini_arithmetic_gate_rejects_zero_literal_divisor(tmp_path: Path) -> None:
    source = _source("return x % 0")
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is True


def test_nagini_arithmetic_gate_rejects_variable_divisor(tmp_path: Path) -> None:
    source = _source("return x // y", params="x: int, y: int")
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is True


@pytest.mark.parametrize(
    "guard",
    [
        "y > 0",
        "y >= 1",
        "0 < y",
        "1 <= y",
        "y > 3",
        "y >= 4",
        "3 < y",
        "4 <= y",
    ],
)
@pytest.mark.parametrize("expression", ["x // y", "x % y"])
def test_nagini_arithmetic_gate_accepts_guarded_positive_variable_divisor(
    tmp_path: Path, guard: str, expression: str
) -> None:
    source = _source(
        f"return {expression}",
        params="x: int, y: int",
        requires=(guard,),
        ensures=("result() == result()",),
    )
    root, obligation = _obligation(tmp_path, source)
    harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is False
    assert expression in harness


@pytest.mark.parametrize(
    "guard",
    [
        "y >= 0",
        "y != 0",
        "y > -1",
        "y < 1",
        "y <= 0",
        "0 <= y",
        "y > True",
        "y > 0 and x >= 0",
        "0 < y < 10",
    ],
)
def test_nagini_arithmetic_gate_rejects_non_positive_or_non_integer_guard(tmp_path: Path, guard: str) -> None:
    source = _source(
        "return x // y",
        params="x: int, y: int",
        requires=(guard,),
        ensures=("result() == result()",),
    )
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is True


@pytest.mark.parametrize(
    ("params", "expression"),
    [
        ("x: int, y: float", "x // y"),
        ("x: int, y: bool", "x // y"),
        ("x: int, y: int", "x // (y + 1)"),
    ],
)
def test_nagini_arithmetic_gate_rejects_non_int_or_expression_divisor(
    tmp_path: Path, params: str, expression: str
) -> None:
    source = _source(
        f"return {expression}",
        params=params,
        requires=("y > 0",),
        ensures=("result() == result()",),
    )
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is True


@pytest.mark.parametrize("body", ["y = -1\n    return x // y", "y += 1\n    return x % y"])
def test_nagini_arithmetic_gate_rejects_rebound_guarded_divisor(tmp_path: Path, body: str) -> None:
    source = _source(
        body,
        params="x: int, y: int",
        requires=("y > 0",),
        ensures=("result() == result()",),
    )
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is True


def test_nested_function_bodies_are_rejected_by_v2_extraction(tmp_path: Path) -> None:
    source = _source(
        "def inner(y: int) -> int:\n        return x // y\n    return x",
        params="x: int, y: int",
        requires=("y > 0",),
        ensures=("result() == result()",),
    )
    root = write_project(tmp_path, source)
    result = extract_project(root)
    assert result.functions[0].supported is False
    assert "FunctionDef" in (result.functions[0].unsupported_reason or "")


def test_nagini_arithmetic_gate_accepts_guarded_variable_divisor_in_contracts(tmp_path: Path) -> None:
    source = _source(
        "return x // y",
        params="x: int, y: int",
        requires=("y >= 1",),
        ensures=("result() == x // y",),
    )
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is False


def test_nagini_arithmetic_gate_rejects_unguarded_variable_divisor_in_contracts(tmp_path: Path) -> None:
    source = _source(
        "return x",
        params="x: int, y: int",
        requires=("x >= 0",),
        ensures=("result() == x // y",),
    )
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is True


def test_nagini_arithmetic_gate_rejects_true_division(tmp_path: Path) -> None:
    source = _source("return x / 2", returns="float")
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is True


def test_nagini_arithmetic_gate_scans_contracts(tmp_path: Path) -> None:
    source = _source("return x", ensures=("result() == x // 0",))
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is True


def test_nagini_builtin_gate_allows_nested_two_integer_min_max(tmp_path: Path) -> None:
    source = _source("return min(max(x, 0), y)", params="x: int, y: int")
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_min_max is False


def test_nagini_builtin_gate_rejects_single_argument_min(tmp_path: Path) -> None:
    source = _source("return min(x)")
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_min_max is True


def test_nagini_lowers_three_argument_max(tmp_path: Path) -> None:
    source = _source("return max(x, 1, 2)")
    root, obligation = _obligation(tmp_path, source)
    harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_min_max is False
    assert "max(max(x, 1), 2)" in harness


def test_nagini_lowers_min_max_in_contracts(tmp_path: Path) -> None:
    source = _source(
        "return x",
        ensures=("result() == min(x, 1, 2)",),
    )
    root, obligation = _obligation(tmp_path, source)
    harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_min_max is False
    assert "min(min(x, 1), 2)" in harness


def test_nagini_builtin_gate_rejects_boolean_argument(tmp_path: Path) -> None:
    source = _source("return min(x, True)")
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_min_max is True


def test_nagini_builtin_gate_rejects_boolean_parameter(tmp_path: Path) -> None:
    source = _source("return min(x, flag)", params="x: int, flag: bool")
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_min_max is True


def test_nagini_builtin_gate_scans_contracts(tmp_path: Path) -> None:
    source = _source("return x", params="x: int, flag: bool", ensures=("result() == min(x, flag)",))
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_min_max is True


def test_nagini_harness_lowers_for_loop_invariants(tmp_path: Path) -> None:
    source = (
        "from pyprove import ensures, invariant, pyprove, requires, result\n"
        "\n"
        "@pyprove\n"
        "def count(n: int) -> int:\n"
        "    requires(lambda: n >= 0)\n"
        "    ensures(lambda: result() == n)\n"
        "    total = 0\n"
        "    for i in range(n):\n"
        "        invariant(lambda: 0 <= i <= n)\n"
        "        invariant(lambda: total >= 0)\n"
        "        total += 1\n"
        "    return total\n"
    )
    root, obligation = _obligation(tmp_path, source)
    harness, info = build_harness(obligation, root, mode="nagini")
    assert info.has_loops is True
    assert info.has_invariants is True
    assert info.structurally_total is True
    assert "Invariant(0 <= i <= n)" in harness
    assert "Invariant(total >= 0)" in harness
    assert "Decreases" not in harness
    assert "lambda:" not in harness


def test_nagini_harness_rejects_variant_clauses_fail_closed(tmp_path: Path) -> None:
    source = (
        "from pyprove import invariant, pyprove, requires, variant\n"
        "\n"
        "@pyprove\n"
        "def count(n: int) -> int:\n"
        "    requires(lambda: n >= 0)\n"
        "    i = 0\n"
        "    while i < n:\n"
        "        invariant(lambda: 0 <= i <= n)\n"
        "        variant(lambda: n - i)\n"
        "        i += 1\n"
        "    return i\n"
    )
    root, obligation = _obligation(tmp_path, source)
    with pytest.raises(HarnessError, match="variants"):
        build_harness(obligation, root, mode="nagini")


def test_nagini_harness_lowers_quantifiers_and_connectives(tmp_path: Path) -> None:
    source = (
        "from pyprove import ensures, forall, implies, pyprove, requires, result, typed\n"
        "\n"
        "@pyprove\n"
        "def quantify(n: int) -> int:\n"
        "    requires(lambda: n >= 0)\n"
        "    requires(lambda: forall(range(n), lambda i: implies(i >= 0, typed(i + 1, int) > 0)))\n"
        "    ensures(lambda: result() == n)\n"
        "    return n\n"
    )
    root, obligation = _obligation(tmp_path, source)
    harness, info = build_harness(obligation, root, mode="nagini")
    assert info.has_quantifiers is True
    assert info.has_typed is True
    assert "Forall(range(n), lambda i: not i >= 0 or i + 1 > 0)" in harness
    assert "Ensures(Result() == n)" in harness


def test_nagini_harness_lowers_class_invariants_on_methods(tmp_path: Path) -> None:
    source = (
        "from pyprove import ensures, invariant, old, pyprove, requires, result\n"
        "\n"
        "@pyprove\n"
        "class Counter:\n"
        "    value: int\n"
        "    invariant(lambda self: self.value >= 0)\n"
        "    def __init__(self, value: int) -> None:\n"
        "        requires(lambda: value >= 0)\n"
        "        self.value = value\n"
        "    def add(self, delta: int) -> int:\n"
        "        requires(lambda: delta >= 0)\n"
        "        ensures(lambda: result() == old(self.value) + delta)\n"
        "        self.value += delta\n"
        "        return self.value\n"
    )
    root = write_project(tmp_path, source)
    manifest = build_manifest(extract_project(root))
    by_id = {record.item_path: record for record in manifest.obligations}
    harness, info = build_harness(by_id["app.Counter.add"].obligation_dict(), root, mode="nagini")
    assert info.has_methods is True
    assert info.has_classes is True
    assert "class Counter:" in harness
    assert "Requires(self.value >= 0)" in harness
    assert "Requires(delta >= 0)" in harness
    assert (
        "Ensures(Old(self.value) + delta == Result())" in harness
        or "Ensures(Result() == Old(self.value) + delta)" in harness
    )
    init_harness, _init_info = build_harness(by_id["app.Counter.__init__"].obligation_dict(), root, mode="nagini")
    assert "Requires(value >= 0)" in init_harness
    assert "Ensures(self.value >= 0)" in init_harness
    assert "Requires(self.value >= 0)" not in init_harness


@pytest.mark.parametrize("mode", ["crosshair", "esbmc", "touchstone"])
def test_non_nagini_harnesses_fail_closed_on_loops_and_methods(tmp_path: Path, mode: str) -> None:
    loop_source = (
        "from pyprove import invariant, pyprove, requires, variant\n"
        "\n"
        "@pyprove\n"
        "def count(n: int) -> int:\n"
        "    requires(lambda: n >= 0)\n"
        "    i = 0\n"
        "    while i < n:\n"
        "        invariant(lambda: 0 <= i <= n)\n"
        "        variant(lambda: n - i)\n"
        "        i += 1\n"
        "    return i\n"
    )
    root, obligation = _obligation(tmp_path / "loop", loop_source)
    with pytest.raises(HarnessError):
        build_harness(obligation, root, mode=mode)
    method_source = (
        "from pyprove import invariant, pyprove, requires\n"
        "\n"
        "@pyprove\n"
        "class Counter:\n"
        "    value: int\n"
        "    invariant(lambda self: self.value >= 0)\n"
        "    def get(self) -> int:\n"
        "        requires(lambda: self.value >= 0)\n"
        "        return self.value\n"
    )
    root2 = write_project(tmp_path / "method", method_source)
    manifest2 = build_manifest(extract_project(root2))
    with pytest.raises(HarnessError):
        build_harness(manifest2.obligations[0].obligation_dict(), root2, mode=mode)
