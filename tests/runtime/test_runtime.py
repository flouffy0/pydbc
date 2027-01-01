"""Tests for opt-in runtime contract evaluation."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from pyprove.contracts import ensures, requires
from pyprove.grammar import ContractSyntaxError
from pyprove.runtime import ContractEvaluationError, ContractViolation, check_contracts

if TYPE_CHECKING:
    from pathlib import Path


def test_check_contracts_enforces_requires_and_ensures() -> None:
    calls: list[int] = []

    @requires("x >= 0")
    @ensures("result == x + 1")
    def increment(x: int) -> int:
        calls.append(x)
        return x + 1

    assert check_contracts(increment, 4) == 5
    assert calls == [4]
    with pytest.raises(ContractViolation, match="requires"):
        check_contracts(increment, -1)
    assert calls == [4]


def test_check_contracts_supports_old_and_safe_builtins() -> None:
    @requires("x >= 0")
    @ensures("result == min(old(x) + 1, abs(-10))")
    def increment(x: int) -> int:
        return x + 1

    assert check_contracts(increment, 4) == 5


def test_check_contracts_raises_on_false_ensure() -> None:
    @ensures("result > x")
    def identity(x: int) -> int:
        return x

    with pytest.raises(ContractViolation, match="ensures"):
        check_contracts(identity, 0)


def test_check_contracts_rejects_unknown_names_and_calls(tmp_path: Path) -> None:
    marker = tmp_path / "marker"
    executed: list[int] = []

    def dangerous(value: int) -> bool:
        executed.append(value)
        marker.write_text("owned", encoding="utf-8")
        return True

    @requires("dangerous(x)")
    def via_global(x: int) -> int:
        return x

    with pytest.raises(ContractSyntaxError):
        check_contracts(via_global, 1)
    assert not marker.exists()
    assert executed == []

    @requires("__import__('pathlib').Path('marker').write_text('owned')")
    def via_import(x: int) -> int:
        return x

    with pytest.raises(ContractSyntaxError):
        check_contracts(via_import, 1)
    assert not marker.exists()


def test_check_contracts_rejects_result_in_requires_and_old_in_requires() -> None:
    @requires("result >= 0")
    def bad_result(x: int) -> int:
        return x

    with pytest.raises(ContractSyntaxError):
        check_contracts(bad_result, 1)

    @requires("old(x) >= 0")
    def bad_old(x: int) -> int:
        return x

    with pytest.raises(ContractSyntaxError):
        check_contracts(bad_old, 1)


def test_check_contracts_rejects_invalid_arithmetic_without_escaping() -> None:
    @ensures("result == result // 0")
    def bad(x: int) -> int:
        return x

    with pytest.raises(ContractEvaluationError):
        check_contracts(bad, 1)
