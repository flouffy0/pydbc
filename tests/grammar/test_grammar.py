"""Tests for contract expression grammar validation."""

from __future__ import annotations

import pytest

from pyprove.grammar import ContractSyntaxError, parse_expression


@pytest.mark.parametrize(
    ("source", "canonical"),
    [
        ("x>=0", "x >= 0"),
        ("x + 1 == 2 * y", "x + 1 == 2 * y"),
        ("not (x < 0 or y == 0)", "not (x < 0 or y == 0)"),
        ("abs(x) >= min(1, y)", "abs(x) >= min(1, y)"),
    ],
)
def test_portable_expressions_are_canonicalized(source: str, canonical: str) -> None:
    parsed = parse_expression(source, params=("x", "y"))
    assert parsed.canonical == canonical
    assert parsed.names == frozenset({"x", "y"} - ({"y"} if "y" not in source else set()))


def test_result_and_old_are_context_sensitive() -> None:
    with pytest.raises(ContractSyntaxError) as direct_result:
        parse_expression("result >= x", params=("x",), allow_result=False)
    assert direct_result.value.code == "PYPROVE-CONTRACT-RESULT"
    parsed = parse_expression("result >= old(x)", params=("x",), allow_result=True, allow_old=True)
    assert parsed.uses_result is True
    assert parsed.uses_old is True
    with pytest.raises(ContractSyntaxError) as early_old:
        parse_expression("old(x) >= 0", params=("x",), allow_old=False)
    assert early_old.value.code == "PYPROVE-CONTRACT-OLD"


def test_unknown_name_is_rejected() -> None:
    with pytest.raises(ContractSyntaxError) as exc:
        parse_expression("x + missing > 0", params=("x",))
    assert exc.value.code == "PYPROVE-CONTRACT-UNKNOWN-NAME"


@pytest.mark.parametrize("source", ["x.method()", "x[0]", "lambda y: y", "[x for x in y]", "__import__('os')"])
def test_unsupported_expressions_fail_closed(source: str) -> None:
    with pytest.raises(ContractSyntaxError):
        parse_expression(source, params=("x", "y"))


def test_invalid_syntax_fails_closed() -> None:
    with pytest.raises(ContractSyntaxError) as exc:
        parse_expression("x >= ", params=("x",))
    assert exc.value.code == "PYPROVE-CONTRACT-SYNTAX"
