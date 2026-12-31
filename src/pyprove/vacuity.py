from __future__ import annotations

import ast
from collections.abc import Callable
from dataclasses import dataclass

from pyprove.diagnostics import Diagnostic
from pyprove.grammar import parse_tree
from pyprove.manifest import Manifest
from pyprove.models import ContractRecord, FunctionRecord


@dataclass(frozen=True, slots=True)
class MutationResult:
    name: str
    caught: bool
    detail: str = ""


def _is_falsey_constant(expression: str) -> bool:
    tree = parse_tree(expression)
    if isinstance(tree.body, ast.Constant):
        return tree.body.value in (False, 0, 0.0, "", None)
    return False


def _is_truthy_constant(expression: str) -> bool:
    tree = parse_tree(expression)
    if isinstance(tree.body, ast.Constant):
        return tree.body.value in (True, 1, 1.0)
    return False


def _conjuncts(expression: str) -> list[ast.expr]:
    tree = parse_tree(expression)
    if isinstance(tree.body, ast.BoolOp) and isinstance(tree.body.op, ast.And):
        return list(tree.body.values)
    return [tree.body]


def _simple_compare(node: ast.expr) -> tuple[str, str, int | float] | None:
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and len(node.comparators) == 1:
        left, right = node.left, node.comparators[0]
        op = node.ops[0]
        if (
            isinstance(left, ast.Name)
            and isinstance(right, ast.Constant)
            and isinstance(right.value, (int, float))
            and not isinstance(right.value, bool)
        ):
            op_name = {ast.Gt: ">", ast.GtE: ">=", ast.Lt: "<", ast.LtE: "<=", ast.Eq: "==", ast.NotEq: "!="}.get(
                type(op)
            )
            if op_name:
                return left.id, op_name, right.value
        if (
            isinstance(right, ast.Name)
            and isinstance(left, ast.Constant)
            and isinstance(left.value, (int, float))
            and not isinstance(left.value, bool)
        ):
            op_name = {ast.Gt: "<", ast.GtE: "<=", ast.Lt: ">", ast.LtE: ">=", ast.Eq: "==", ast.NotEq: "!="}.get(
                type(op)
            )
            if op_name:
                return right.id, op_name, left.value
    return None


def _contradiction(expression: str) -> str | None:
    lower: dict[str, tuple[float, bool]] = {}
    upper: dict[str, tuple[float, bool]] = {}
    equal: dict[str, float] = {}
    for node in _conjuncts(expression):
        compare = _simple_compare(node)
        if compare is None:
            continue
        name, op, value = compare
        numeric = float(value)
        if op == ">":
            lower[name] = (numeric, True)
        elif op == ">=":
            lower[name] = (numeric, False)
        elif op == "<":
            upper[name] = (numeric, True)
        elif op == "<=":
            upper[name] = (numeric, False)
        elif op == "==":
            if name in equal and equal[name] != numeric:
                return f"{name} == {equal[name]} and {name} == {numeric}"
            equal[name] = numeric
    for name, (low, low_strict) in lower.items():
        if name in upper:
            high, high_strict = upper[name]
            if low > high or (low == high and (low_strict or high_strict)):
                return f"lower bound {low} exceeds upper bound {high} for {name}"
        if name in equal:
            value = equal[name]
            if value < low or (value == low and low_strict):
                return f"{name} == {value} contradicts lower bound {low}"
    for name, value in equal.items():
        if name in upper:
            high, high_strict = upper[name]
            if value > high or (value == high and high_strict):
                return f"{name} == {value} contradicts upper bound {high}"
    return None


def clause_diagnostics(function: FunctionRecord, contract: ContractRecord) -> list[Diagnostic]:
    diagnostics: list[Diagnostic] = []
    if contract.kind == "requires" and _is_falsey_constant(contract.canonical):
        diagnostics.append(
            Diagnostic(
                code="PYPROVE-VACUITY-FALSE-REQUIRES",
                message=f"{function.item_path}: requires clause is false and proves nothing",
                path=function.path,
                line=contract.line,
                column=contract.column,
                function_id=function.item_path,
                obligation_id=function.obligation_id,
            )
        )
    if contract.kind == "ensures" and _is_truthy_constant(contract.canonical):
        diagnostics.append(
            Diagnostic(
                code="PYPROVE-VACUITY-TRIVIAL-ENSURES",
                message=f"{function.item_path}: ensures clause is trivially true",
                path=function.path,
                line=contract.line,
                column=contract.column,
                function_id=function.item_path,
                obligation_id=function.obligation_id,
            )
        )
    if contract.kind == "requires":
        contradiction = _contradiction(contract.canonical)
        if contradiction is not None:
            diagnostics.append(
                Diagnostic(
                    code="PYPROVE-VACUITY-CONTRADICTION",
                    message=f"{function.item_path}: contradictory precondition: {contradiction}",
                    path=function.path,
                    line=contract.line,
                    column=contract.column,
                    function_id=function.item_path,
                    obligation_id=function.obligation_id,
                )
            )
    return diagnostics


def spec_strength_diagnostics(manifest: Manifest) -> tuple[Diagnostic, ...]:
    diagnostics: list[Diagnostic] = []
    for function in manifest.functions:
        for contract in function.contracts:
            diagnostics.extend(clause_diagnostics(function, contract))
    return tuple(sorted(diagnostics, key=lambda diagnostic: diagnostic.sort_key()))


def run_mutation_probe(
    mutants: dict[str, str],
    check: Callable[[str, str], bool],
) -> tuple[MutationResult, ...]:
    results: list[MutationResult] = []
    for name, source in sorted(mutants.items()):
        try:
            caught = bool(check(name, source))
        except Exception as exc:
            results.append(MutationResult(name=name, caught=False, detail=str(exc)))
        else:
            results.append(MutationResult(name=name, caught=caught, detail=""))
    return tuple(results)
