"""Tests for v2 specification grammar validation and canonicalization."""

from __future__ import annotations

import ast

import pytest

from pyprove.grammar import (
    ContractSyntaxError,
    ParsedExpression,
    PureCall,
    SpecContext,
    TypeInfo,
    parse_measure_expression,
    parse_spec_expression,
    parse_type_node,
)

CLASSES = {"Summary": {"total": "int", "count": "int"}, "Node": {"value": "int"}}
INT_TYPE = TypeInfo("int", "int")
LIST_INT_TYPE = TypeInfo("list[int]", "list", (INT_TYPE,))
SUMMARY_TYPE = TypeInfo("Summary", "Summary")


def _parse(  # noqa: PLR0913 - test helper context knobs
    expression: str,
    *,
    scope: dict[str, TypeInfo | None] | None = None,
    pure_calls: dict[str, PureCall] | None = None,
    return_type: TypeInfo | None = SUMMARY_TYPE,
    allow_result: bool = False,
    allow_old: bool = False,
) -> ParsedExpression:
    context = SpecContext(
        scope=scope if scope is not None else {"x": INT_TYPE, "n": INT_TYPE, "values": LIST_INT_TYPE},
        classes=CLASSES,
        pure_calls=pure_calls if pure_calls is not None else {},
        return_type=return_type,
        allow_result=allow_result,
        allow_old=allow_old,
    )
    return parse_spec_expression(ast.parse(expression, mode="eval").body, context=context)


@pytest.mark.parametrize(
    ("source", "canonical"),
    [
        ("x>=0", "x >= 0"),
        ("x + 1 == 2 * n", "x + 1 == 2 * n"),
        ("not (x < 0 or x >= 10)", "not (x < 0 or x >= 10)"),
        ("abs(x) >= min(1, x)", "abs(x) >= min(1, x)"),
        ("len(values) >= 0", "len(values) >= 0"),
    ],
)
def test_v2_expressions_are_canonicalized(source: str, canonical: str) -> None:
    parsed = _parse(source)
    assert parsed.canonical == canonical
    assert parsed.names


def test_typed_literals_result_old_let_and_quantifiers() -> None:
    parsed = _parse(
        "forall(range(n), lambda i: implies(values[i] >= 0, typed(0, int) <= values[i]))",
    )
    assert parsed.canonical == "forall(range(n), lambda i: implies(values[i] >= 0, typed(0, int) <= values[i]))"
    assert parsed.uses_quantifiers is True
    assert parsed.uses_typed is True

    result_parsed = _parse(
        "let(n, int, lambda count: result(Summary).count == count and old(x) >= 0)",
        allow_result=True,
        allow_old=True,
    )
    assert result_parsed.uses_result is True
    assert result_parsed.uses_old is True
    assert "count" in result_parsed.canonical


def test_type_domain_quantifiers_are_recorded() -> None:
    parsed = _parse("forall(int, lambda i: i >= 0)")
    assert parsed.uses_type_domains is True
    parsed_class = _parse("exists(Summary, lambda item: item.count > 0)")
    assert parsed_class.uses_type_domains is True


def test_result_and_old_are_context_sensitive() -> None:
    with pytest.raises(ContractSyntaxError) as direct_result:
        _parse("result() >= x")
    assert direct_result.value.code == "PYPROVE-CONTRACT-RESULT"
    parsed = _parse("result() == old(x)", allow_result=True, allow_old=True)
    assert parsed.uses_result is True
    assert parsed.uses_old is True
    with pytest.raises(ContractSyntaxError) as early_old:
        _parse("old(x) >= 0")
    assert early_old.value.code == "PYPROVE-CONTRACT-OLD"


def test_unknown_name_is_rejected() -> None:
    with pytest.raises(ContractSyntaxError) as exc:
        _parse("x + missing > 0")
    assert exc.value.code == "PYPROVE-CONTRACT-UNKNOWN-NAME"


def test_binder_shadowing_is_rejected() -> None:
    with pytest.raises(ContractSyntaxError) as exc:
        _parse("forall(range(3), lambda x: x >= 0)")
    assert exc.value.code == "PYPROVE-CONTRACT-SHADOW"
    with pytest.raises(ContractSyntaxError) as exc_result:
        _parse("forall(range(3), lambda result: result >= 0)")
    assert exc_result.value.code == "PYPROVE-CONTRACT-SHADOW"


def test_struct_field_access_and_unknown_field() -> None:
    parsed = _parse("result().total >= 0", allow_result=True)
    assert parsed.canonical == "result().total >= 0"
    assert "field_access" in parsed.features
    with pytest.raises(ContractSyntaxError) as exc:
        _parse("result().missing >= 0", allow_result=True)
    assert exc.value.code == "PYPROVE-CONTRACT-UNKNOWN-FIELD"
    with pytest.raises(ContractSyntaxError) as unknown:
        _parse("n.missing >= 0")
    assert unknown.value.code == "PYPROVE-CONTRACT-ATTRIBUTE"


@pytest.mark.parametrize(
    "source",
    [
        "x.method()",
        "lambda y: y",
        "[y for y in values]",
        "__import__('os')",
        "dangerous(x)",
        "x if x > 0 else 0",
    ],
)
def test_unsupported_expressions_fail_closed(source: str) -> None:
    with pytest.raises(ContractSyntaxError):
        _parse(source)


def test_pure_predicate_calls_are_validated() -> None:
    pure_calls = {"positive": PureCall("positive", 1, 1, returns_bool=True)}
    parsed = _parse("positive(x)", pure_calls=pure_calls)
    assert "pure_calls" in parsed.features
    with pytest.raises(ContractSyntaxError):
        _parse("positive(x, x)", pure_calls=pure_calls)


def test_types_parse_builtins_containers_unions_and_known_classes() -> None:
    for text in (
        "int",
        "list[int]",
        "tuple[int, str]",
        "tuple[int, ...]",
        "dict[str, list[int]]",
        "set[int]",
        "Optional[int]",
        "int | None",
        "Summary",
        "list[Summary]",
    ):
        info = parse_type_node(ast.parse(text, mode="eval").body, classes=CLASSES)
        assert info.canonical
    with pytest.raises(ContractSyntaxError) as exc:
        parse_type_node(ast.parse("Missing", mode="eval").body, classes=CLASSES)
    assert exc.value.code == "PYPROVE-CONTRACT-UNKNOWN-TYPE"
    with pytest.raises(ContractSyntaxError):
        parse_type_node(ast.parse("list", mode="eval").body, classes=CLASSES)


def test_measures_accept_integer_and_tuple_but_reject_booleans() -> None:
    context = SpecContext(scope={"x": INT_TYPE, "values": LIST_INT_TYPE}, classes=CLASSES, return_type=None)
    parsed = parse_measure_expression(ast.parse("(len(values), x)", mode="eval").body, context=context)
    assert "len(values)" in parsed.canonical
    assert "x" in parsed.canonical
    with pytest.raises(ContractSyntaxError):
        parse_measure_expression(ast.parse("x >= 0", mode="eval").body, context=context)
    with pytest.raises(ContractSyntaxError):
        parse_measure_expression(ast.parse("x + 0.5", mode="eval").body, context=context)
