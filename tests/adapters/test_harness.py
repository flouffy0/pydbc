"""Tests for adapter harness generation and structural gates."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from tests.conftest import write_project

from pyprove.adapters._harness import build_harness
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
    contracts: str = "@ensures('result == result')\n",
    params: str = "x: int",
    returns: str = "int",
) -> str:
    return f"from pyprove import ensures, requires\n\n{contracts}def target({params}) -> {returns}:\n    {body}\n"


def test_touchstone_harness_keeps_old_contract_before_function(tmp_path: Path) -> None:
    source = _source(
        "return x + 1",
        contracts="@requires('x >= 0')\n@ensures('result > old(x)')\n",
    )
    root, obligation = _obligation(tmp_path, source)
    harness, info = build_harness(obligation, root, mode="touchstone")
    assert info.has_old is True
    assert "old(x)" in harness
    assert "@ensure" in harness


def test_touchstone_float_scope_detects_float_constant_in_contract(tmp_path: Path) -> None:
    source = _source(
        "return x",
        contracts="@ensures('result >= x + 0.5')\n",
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
    source = _source("return x", contracts="@ensures('result == x // -2')\n")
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
        contracts=f"@requires('{guard}')\n@ensures('result == result')\n",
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
        contracts=f"@requires('{guard}')\n@ensures('result == result')\n",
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
        contracts="@requires('y > 0')\n@ensures('result == result')\n",
    )
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is True


@pytest.mark.parametrize("body", ["y = -1\n    return x // y", "y += 1\n    return x % y"])
def test_nagini_arithmetic_gate_rejects_rebound_guarded_divisor(tmp_path: Path, body: str) -> None:
    source = _source(
        body,
        params="x: int, y: int",
        contracts="@requires('y > 0')\n@ensures('result == result')\n",
    )
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is True


def test_nagini_arithmetic_gate_rejects_nested_shadowed_divisor(tmp_path: Path) -> None:
    source = _source(
        "def inner(y: int) -> int:\n        return x // y\n    return x",
        params="x: int, y: int",
        contracts="@requires('y > 0')\n@ensures('result == result')\n",
    )
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is True


def test_nagini_arithmetic_gate_accepts_guarded_variable_divisor_in_contracts(tmp_path: Path) -> None:
    source = _source(
        "return x // y",
        params="x: int, y: int",
        contracts="@requires('y >= 1')\n@ensures('result == x // y')\n",
    )
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_arithmetic is False


def test_nagini_arithmetic_gate_rejects_unguarded_variable_divisor_in_contracts(tmp_path: Path) -> None:
    source = _source(
        "return x",
        params="x: int, y: int",
        contracts="@requires('x >= 0')\n@ensures('result == x // y')\n",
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
    source = _source("return x", contracts="@ensures('result == x // 0')\n")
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
        contracts="@ensures('result == min(x, 1, 2)')\n",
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
    source = _source("return x", params="x: int, flag: bool", contracts="@ensures('result == min(x, flag)')\n")
    root, obligation = _obligation(tmp_path, source)
    _harness, info = build_harness(obligation, root, mode="nagini")
    assert info.nagini_unsafe_min_max is True
