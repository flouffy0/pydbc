"""Opt-in runtime contract checks. Never used by the decorators automatically."""

from __future__ import annotations

import ast
import inspect
import operator
from collections.abc import Callable, Iterable, Mapping
from typing import Any

from pyprove.contracts import get_contracts
from pyprove.grammar import parse_expression

_BINARY_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
}
_UNARY_OPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
    ast.Not: operator.not_,
    ast.Invert: operator.invert,
}
_COMPARE_OPS = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.Is: operator.is_,
    ast.IsNot: operator.is_not,
}
_SAFE_CALLS = {"abs": abs, "min": min, "max": max}


class ContractViolation(AssertionError):
    """Raised when an opt-in runtime contract check fails."""


class ContractEvaluationError(ValueError):
    """Raised when a validated contract expression cannot be evaluated safely."""


def _evaluate_node(node: ast.AST, values: Mapping[str, Any], old_values: Mapping[str, Any]) -> Any:
    if isinstance(node, ast.Expression):
        return _evaluate_node(node.body, values, old_values)
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        if node.id in values:
            return values[node.id]
        raise ContractEvaluationError(f"unknown contract name {node.id!r}")
    if isinstance(node, ast.UnaryOp):
        operation = _UNARY_OPS.get(type(node.op))
        if operation is None:
            raise ContractEvaluationError(f"unsupported unary operator {type(node.op).__name__}")
        return operation(_evaluate_node(node.operand, values, old_values))
    if isinstance(node, ast.BinOp):
        operation = _BINARY_OPS.get(type(node.op))
        if operation is None:
            raise ContractEvaluationError(f"unsupported binary operator {type(node.op).__name__}")
        return operation(
            _evaluate_node(node.left, values, old_values),
            _evaluate_node(node.right, values, old_values),
        )
    if isinstance(node, ast.BoolOp):
        if isinstance(node.op, ast.And):
            result: Any = True
            for value in node.values:
                result = _evaluate_node(value, values, old_values)
                if not result:
                    return result
            return result
        if isinstance(node.op, ast.Or):
            result = False
            for value in node.values:
                result = _evaluate_node(value, values, old_values)
                if result:
                    return result
            return result
        raise ContractEvaluationError(f"unsupported boolean operator {type(node.op).__name__}")
    if isinstance(node, ast.Compare):
        left = _evaluate_node(node.left, values, old_values)
        for operation_node, comparator in zip(node.ops, node.comparators, strict=True):
            operation = _COMPARE_OPS.get(type(operation_node))
            if operation is None:
                raise ContractEvaluationError(f"unsupported comparison operator {type(operation_node).__name__}")
            right = _evaluate_node(comparator, values, old_values)
            if not operation(left, right):
                return False
            left = right
        return True
    if isinstance(node, ast.Call):
        if not isinstance(node.func, ast.Name):
            raise ContractEvaluationError("only direct safe calls are allowed")
        if node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
            raise ContractEvaluationError("keyword and starred contract calls are not allowed")
        if node.func.id == "old":
            if len(node.args) != 1 or not isinstance(node.args[0], ast.Name):
                raise ContractEvaluationError("old(...) takes one parameter name")
            name = node.args[0].id
            if name not in old_values:
                raise ContractEvaluationError(f"old({name}) is unavailable")
            return old_values[name]
        if node.func.id not in _SAFE_CALLS:
            raise ContractEvaluationError(f"unsupported contract call {node.func.id!r}")
        arguments = [_evaluate_node(arg, values, old_values) for arg in node.args]
        return _SAFE_CALLS[node.func.id](*arguments)
    raise ContractEvaluationError(f"unsupported contract node {type(node).__name__}")


def evaluate_contract_expression(
    expression: str,
    *,
    params: Iterable[str],
    values: Mapping[str, Any],
    allow_result: bool = False,
    allow_old: bool = False,
    old_values: Mapping[str, Any] | None = None,
) -> Any:
    """Evaluate one grammar-validated contract expression without Python eval."""
    parsed = parse_expression(expression, params=params, allow_result=allow_result, allow_old=allow_old)
    tree = ast.parse(parsed.canonical, mode="eval")
    return _evaluate_node(tree, values, values if old_values is None else old_values)


def check_contracts[F: Callable[..., Any]](func: F, *args: Any, **kwargs: Any) -> Any:
    """Evaluate attached contract strings for one call and return the result."""
    bundle = get_contracts(func)
    if not bundle.clauses:
        return func(*args, **kwargs)
    signature = inspect.signature(func)
    bound = signature.bind(*args, **kwargs)
    bound.apply_defaults()
    params = tuple(signature.parameters)
    values = {name: bound.arguments[name] for name in params if name in bound.arguments}
    old_values = dict(values)
    name = getattr(func, "__name__", repr(func))
    for clause in bundle.clauses:
        if clause.kind != "requires":
            continue
        try:
            passed = bool(
                evaluate_contract_expression(
                    clause.expression,
                    params=params,
                    values=values,
                    allow_result=False,
                    allow_old=False,
                    old_values=old_values,
                )
            )
        except (TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
            raise ContractEvaluationError(f"cannot evaluate requires({clause.expression}): {exc}") from exc
        if not passed:
            raise ContractViolation(f"requires({clause.expression}) violated for {name}")
    result = func(*args, **kwargs)
    result_values = {**values, "result": result}
    for clause in bundle.clauses:
        if clause.kind != "ensures":
            continue
        try:
            passed = bool(
                evaluate_contract_expression(
                    clause.expression,
                    params=params,
                    values=result_values,
                    allow_result=True,
                    allow_old=True,
                    old_values=old_values,
                )
            )
        except (TypeError, ValueError, ZeroDivisionError, OverflowError) as exc:
            raise ContractEvaluationError(f"cannot evaluate ensures({clause.expression}): {exc}") from exc
        if not passed:
            raise ContractViolation(f"ensures({clause.expression}) violated for {name}")
    return result
