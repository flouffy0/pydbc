"""AST harness generation for pyprove adapters (no pyprove runtime import needed)."""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, override

if TYPE_CHECKING:
    from pathlib import Path

_ALLOWED_CALLS = frozenset({"abs", "min", "max", "len", "range"})
_MIN_MAX_ARITY = 2
_TYPED_ARITY = 2
_QUANTIFIER_ARITY = 2
_CONNECTIVE_ARITY = 2
_LET_ARITY = 3


class HarnessError(Exception):
    """Raised when a contract or function cannot be translated."""


class _ReturnRewriter(ast.NodeTransformer):
    def __init__(self, ensures_nodes: list[ast.expr]) -> None:
        """Store the ensures expressions inserted before each rewritten return."""
        self.ensures_nodes = ensures_nodes

    @override
    def visit_Return(self, node: ast.Return) -> list[ast.stmt]:
        """Replace a return with result binding, assertions and a final return."""
        value = node.value if node.value is not None else ast.Constant(value=None)
        statements: list[ast.stmt] = [
            ast.Assign(targets=[ast.Name(id="_pyprove_result", ctx=ast.Store())], value=value)
        ]
        statements.extend(ast.Assert(test=copy.deepcopy(ensure_node), msg=None) for ensure_node in self.ensures_nodes)
        statements.append(ast.Return(value=ast.Name(id="_pyprove_result", ctx=ast.Load())))
        return statements


@dataclass(frozen=True, slots=True)
class StructuralInfo:
    """Structural facts derived from a target function/method and its clauses."""

    name: str
    requires: tuple[str, ...]
    ensures: tuple[str, ...]
    has_old: bool
    has_float: bool
    has_imports: bool
    structurally_total: bool
    has_division: bool = False
    has_string: bool = False
    has_min_max: bool = False
    has_true_division: bool = False
    nagini_unsafe_arithmetic: bool = False
    nagini_unsafe_min_max: bool = False
    has_old_expr: bool = False
    has_quantifiers: bool = False
    has_typed: bool = False
    has_loops: bool = False
    has_invariants: bool = False
    has_variants: bool = False
    has_methods: bool = False
    has_classes: bool = False
    has_structs: bool = False
    has_pure_calls: bool = False
    features: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class _Clauses:
    requires: tuple[str, ...]
    ensures: tuple[str, ...]
    class_invariants: tuple[str, ...]
    invariants: dict[int, tuple[str, ...]]
    loop_variants: dict[int, tuple[str, ...]]
    prologue_variants: tuple[str, ...]


def _parse_clauses(obligation: dict[str, Any]) -> _Clauses:
    requires: list[str] = []
    ensures: list[str] = []
    class_invariants: list[str] = []
    invariants: dict[int, list[str]] = {}
    loop_variants: dict[int, list[str]] = {}
    prologue_variants: list[str] = []
    for contract in obligation.get("contracts", []):
        if not isinstance(contract, dict):
            continue
        canonical = str(contract.get("canonical", ""))
        kind = contract.get("kind")
        raw_loop = contract.get("loop")
        loop = raw_loop if isinstance(raw_loop, int) and not isinstance(raw_loop, bool) else None
        if kind == "requires":
            requires.append(canonical)
        elif kind == "ensures":
            ensures.append(canonical)
        elif kind == "class_invariant":
            class_invariants.append(canonical)
        elif kind == "invariant" and loop is not None:
            invariants.setdefault(loop, []).append(canonical)
        elif kind == "variant":
            if loop is not None:
                loop_variants.setdefault(loop, []).append(canonical)
            else:
                prologue_variants.append(canonical)
    return _Clauses(
        requires=tuple(requires),
        ensures=tuple(ensures),
        class_invariants=tuple(class_invariants),
        invariants={key: tuple(value) for key, value in invariants.items()},
        loop_variants={key: tuple(value) for key, value in loop_variants.items()},
        prologue_variants=tuple(prologue_variants),
    )


def obligation_features(obligation: dict[str, Any]) -> frozenset[str]:
    """Return all clause kinds and feature flags used by one obligation."""
    features: set[str] = set()
    raw_features = obligation.get("features", [])
    if isinstance(raw_features, list):
        features.update(item for item in raw_features if isinstance(item, str))
    for contract in obligation.get("contracts", []):
        if isinstance(contract, dict) and isinstance(contract.get("kind"), str):
            features.add(str(contract["kind"]))
    if obligation.get("item_kind") == "method":
        features.update({"methods", "classes"})
    return frozenset(features)


def missing_features(obligation: dict[str, Any], supported: frozenset[str]) -> tuple[str, ...]:
    """Return sorted obligation features not advertised by an adapter."""
    return tuple(sorted(obligation_features(obligation) - supported))


def _contract_name(node: ast.expr) -> str | None:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _parse_expression(expression: str) -> ast.expr:
    try:
        return ast.parse(expression.strip(), mode="eval").body
    except SyntaxError as exc:
        msg = f"invalid contract expression: {exc.msg}"
        raise HarnessError(msg) from exc


def _find_function(tree: ast.Module, name: str) -> ast.FunctionDef:
    matches = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
    if not matches:
        msg = f"function {name!r} was not found in the source module"
        raise HarnessError(msg)
    if len(matches) > 1:
        msg = f"function {name!r} is ambiguous in the source module"
        raise HarnessError(msg)
    return matches[0]


def _contract_kinds(obligation: dict[str, Any]) -> tuple[tuple[str, ...], tuple[str, ...]]:
    requires: list[str] = []
    ensures: list[str] = []
    for contract in obligation.get("contracts", []):
        if not isinstance(contract, dict):
            continue
        canonical = str(contract.get("canonical", ""))
        if contract.get("kind") == "requires":
            requires.append(canonical)
        elif contract.get("kind") == "ensures":
            ensures.append(canonical)
    return tuple(requires), tuple(ensures)


def _uses_old(ensures: tuple[str, ...]) -> bool:
    for expression in ensures:
        for node in ast.walk(_parse_expression(expression)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "old":
                return True
    return False


def _replace_result_and_old(node: ast.expr, *, result_name: str, old_style: str, params: set[str]) -> ast.expr:
    class Rewriter(ast.NodeTransformer):
        """AST transformer that rewrites result and old(...) references."""

        @override
        def visit_Name(self, node: ast.Name) -> ast.AST:
            """Rewrite result to the harness-specific result expression."""
            if node.id == "result":
                if old_style == "call":
                    return ast.Call(func=ast.Name(id=result_name, ctx=ast.Load()), args=[], keywords=[])
                return ast.Name(id=result_name, ctx=node.ctx)
            return node

        @override
        def visit_Call(self, node: ast.Call) -> ast.AST:
            """Rewrite old(name) according to the target harness convention."""
            if isinstance(node.func, ast.Name) and node.func.id == "old" and len(node.args) == 1:
                arg = node.args[0]
                if not isinstance(arg, ast.Name) or arg.id not in params:
                    msg = "old(...) takes one parameter name"
                    raise HarnessError(msg)
                if old_style == "call":
                    return ast.Call(func=ast.Name(id="Old", ctx=ast.Load()), args=[arg], keywords=[])
                if old_style == "snapshot":
                    return ast.Name(id=f"_pyprove_old_{arg.id}", ctx=ast.Load())
                return ast.Name(id=arg.id, ctx=arg.ctx)
            return self.generic_visit(node)

    rewritten = Rewriter().visit(copy.deepcopy(node))
    return ast.fix_missing_locations(rewritten)


def _contract_expressions(requires: tuple[str, ...], ensures: tuple[str, ...]) -> list[ast.expr]:
    expressions: list[ast.expr] = []
    for expression in (*requires, *ensures):
        try:
            expressions.append(_parse_expression(expression))
        except HarnessError:
            continue
    return expressions


def _uses_strings(node: ast.FunctionDef, sources: list[ast.AST]) -> bool:
    annotations = [*(arg.annotation for arg in node.args.args), node.returns]
    if any(
        isinstance(annotation, ast.Name) and annotation.id == "str"
        for annotation in annotations
        if annotation is not None
    ):
        return True
    for source in sources:
        for child in ast.walk(source):
            if isinstance(child, ast.Constant) and isinstance(child.value, str):
                return True
    return False


def _uses_min_max(sources: list[ast.AST]) -> bool:
    for source in sources:
        for child in ast.walk(source):
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id in {"min", "max"}:
                return True
    return False


def _is_positive_int_literal(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and type(node.value) is int and node.value > 0


def _int_constant(node: ast.expr | None) -> int | None:
    if isinstance(node, ast.Constant) and type(node.value) is int:
        return node.value
    return None


def _negative_int_literal(node: ast.expr | None) -> int | None:
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub)
        and isinstance(node.operand, ast.Constant)
        and type(node.operand.value) is int
        and node.operand.value > 0
    ):
        return node.operand.value
    return None


def _positive_guard_name(node: ast.expr, int_params: frozenset[str]) -> str | None:
    if not isinstance(node, ast.Compare) or len(node.ops) != 1 or len(node.comparators) != 1:
        return None
    left = node.left
    right = node.comparators[0]
    operation = node.ops[0]
    if isinstance(left, ast.Name) and left.id in int_params:
        value = _int_constant(right)
        if value is not None:
            if isinstance(operation, ast.Gt) and value >= 0:
                return left.id
            if isinstance(operation, ast.GtE) and value >= 1:
                return left.id
    if isinstance(right, ast.Name) and right.id in int_params:
        value = _int_constant(left)
        if value is not None:
            if isinstance(operation, ast.Lt) and value >= 0:
                return right.id
            if isinstance(operation, ast.LtE) and value >= 1:
                return right.id
    return None


def _positive_guarded_params(requires: tuple[str, ...], int_params: frozenset[str]) -> frozenset[str]:
    guarded: set[str] = set()
    for expression in requires:
        try:
            parsed = _parse_expression(expression)
        except HarnessError:
            continue
        name = _positive_guard_name(parsed, int_params)
        if name is not None:
            guarded.add(name)
    return frozenset(guarded)


def _rebound_names(node: ast.FunctionDef) -> frozenset[str]:
    names: set[str] = set()
    for child in ast.walk(node):
        if child is node:
            continue
        if isinstance(child, ast.Name) and isinstance(child.ctx, (ast.Store, ast.Del)):
            names.add(child.id)
        elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(child.name)
        elif isinstance(child, (ast.Import, ast.ImportFrom)):
            for alias in child.names:
                if alias.name != "*":
                    names.add(alias.asname or alias.name.split(".")[0])
        elif isinstance(child, ast.ExceptHandler) and child.name is not None and child.name != "":
            names.add(child.name)
    return frozenset(names)


def _nested_argument_names(node: ast.FunctionDef) -> frozenset[str]:
    names: set[str] = set()
    for statement in node.body:
        for child in ast.walk(statement):
            if isinstance(child, ast.arg):
                names.add(child.arg)
    return frozenset(names)


def _is_safe_nagini_divisor(
    node: ast.expr | None,
    guarded_params: frozenset[str],
    rebound_names: frozenset[str],
) -> bool:
    if _is_positive_int_literal(node) or _negative_int_literal(node) is not None:
        return True
    return isinstance(node, ast.Name) and node.id in guarded_params and node.id not in rebound_names


def _uses_true_division(sources: list[ast.AST]) -> bool:
    return any(isinstance(child, ast.Div) for source in sources for child in ast.walk(source))


def _may_produce_float(node: ast.AST) -> bool:
    if isinstance(node, ast.Constant):
        return isinstance(node.value, float)
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, ast.Div):
            return True
        if isinstance(node.op, ast.Pow):
            return not (
                isinstance(node.right, ast.Constant) and type(node.right.value) is int and node.right.value >= 0
            )
    if isinstance(node, ast.AugAssign):
        if isinstance(node.op, ast.Div):
            return True
        if isinstance(node.op, ast.Pow):
            return not (
                isinstance(node.value, ast.Constant) and type(node.value.value) is int and node.value.value >= 0
            )
    return False


def _unsafe_nagini_binop(
    node: ast.BinOp,
    guarded_params: frozenset[str],
    rebound_names: frozenset[str],
) -> bool:
    if isinstance(node.op, ast.Div):
        return True
    return isinstance(node.op, (ast.FloorDiv, ast.Mod)) and not _is_safe_nagini_divisor(
        node.right, guarded_params, rebound_names
    )


def _unsafe_nagini_augassign(
    node: ast.AugAssign,
    guarded_params: frozenset[str],
    rebound_names: frozenset[str],
) -> bool:
    if isinstance(node.op, ast.Div):
        return True
    if not isinstance(node.op, (ast.FloorDiv, ast.Mod)):
        return False
    if not _is_safe_nagini_divisor(node.value, guarded_params, rebound_names):
        return True
    return _negative_int_literal(node.value) is not None and not isinstance(node.target, ast.Name)


def _nagini_unsafe_arithmetic(
    sources: list[ast.AST],
    guarded_params: frozenset[str],
    rebound_names: frozenset[str],
) -> bool:
    for source in sources:
        for child in ast.walk(source):
            if isinstance(child, ast.BinOp) and _unsafe_nagini_binop(child, guarded_params, rebound_names):
                return True
            if isinstance(child, ast.AugAssign) and _unsafe_nagini_augassign(child, guarded_params, rebound_names):
                return True
    return False


def _call_is_integer_expression(node: ast.Call, func_name: str, int_params: frozenset[str]) -> bool:
    if node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
        return False
    if func_name == "abs":
        return len(node.args) == 1 and _is_integer_expression(node.args[0], int_params)
    if func_name in {"min", "max"}:
        return len(node.args) >= _MIN_MAX_ARITY and all(_is_integer_expression(arg, int_params) for arg in node.args)
    return False


def _is_integer_expression(node: ast.expr, int_params: frozenset[str]) -> bool:
    if isinstance(node, ast.Constant):
        return type(node.value) is int
    if isinstance(node, ast.Name):
        return node.id in int_params
    if isinstance(node, ast.UnaryOp):
        return isinstance(node.op, (ast.UAdd, ast.USub, ast.Invert)) and _is_integer_expression(
            node.operand, int_params
        )
    if isinstance(node, ast.BinOp):
        return isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod)) and (
            _is_integer_expression(node.left, int_params) and _is_integer_expression(node.right, int_params)
        )
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        return _call_is_integer_expression(node, node.func.id, int_params)
    return False


def _nagini_unsafe_min_max(sources: list[ast.AST], int_params: frozenset[str]) -> bool:
    for source in sources:
        for child in ast.walk(source):
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id in {"min", "max"}:
                if child.keywords or any(isinstance(arg, ast.Starred) for arg in child.args):
                    return True
                if len(child.args) < _MIN_MAX_ARITY:
                    return True
                if not all(_is_integer_expression(arg, int_params) for arg in child.args):
                    return True
    return False


class _NaginiLowerer(ast.NodeTransformer):
    """Rewrite Nagini fragments into Python-equivalent supported forms."""

    @override
    def visit_Call(self, node: ast.Call) -> ast.AST:
        """Lower multi-argument integer min/max calls to nested binary calls."""
        visited = self.generic_visit(node)
        if not isinstance(visited, ast.Call):
            return visited
        node = visited
        if (
            isinstance(node.func, ast.Name)
            and node.func.id in {"min", "max"}
            and len(node.args) > _MIN_MAX_ARITY
            and not node.keywords
            and not any(isinstance(arg, ast.Starred) for arg in node.args)
        ):
            current = node.args[0]
            for arg in node.args[1:]:
                current = ast.Call(
                    func=ast.Name(id=node.func.id, ctx=ast.Load()),
                    args=[current, arg],
                    keywords=[],
                )
            return ast.copy_location(ast.fix_missing_locations(current), node)
        return node

    @override
    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        """Lower floor division and modulo by negative literals exactly."""
        visited = self.generic_visit(node)
        if not isinstance(visited, ast.BinOp):
            return visited
        node = visited
        magnitude = _negative_int_literal(node.right)
        if magnitude is None or not isinstance(node.op, (ast.FloorDiv, ast.Mod)):
            return node
        if isinstance(node.op, ast.FloorDiv):
            replacement = ast.BinOp(
                left=ast.UnaryOp(op=ast.USub(), operand=node.left),
                op=ast.FloorDiv(),
                right=ast.Constant(value=magnitude),
            )
            return ast.copy_location(ast.fix_missing_locations(replacement), node)
        replacement = ast.BinOp(
            left=copy.deepcopy(node.left),
            op=ast.Add(),
            right=ast.BinOp(
                left=ast.Constant(value=magnitude),
                op=ast.Mult(),
                right=ast.BinOp(
                    left=ast.UnaryOp(op=ast.USub(), operand=node.left),
                    op=ast.FloorDiv(),
                    right=ast.Constant(value=magnitude),
                ),
            ),
        )
        return ast.copy_location(ast.fix_missing_locations(replacement), node)

    @override
    def visit_AugAssign(self, node: ast.AugAssign) -> ast.AST:
        """Lower augmented floor division and modulo by negative literals."""
        visited = self.generic_visit(node)
        if not isinstance(visited, ast.AugAssign):
            return visited
        node = visited
        magnitude = _negative_int_literal(node.value)
        if (
            magnitude is None
            or not isinstance(node.op, (ast.FloorDiv, ast.Mod))
            or not isinstance(node.target, ast.Name)
        ):
            return node
        name = node.target.id
        if isinstance(node.op, ast.FloorDiv):
            value: ast.expr = ast.BinOp(
                left=ast.UnaryOp(op=ast.USub(), operand=ast.Name(id=name, ctx=ast.Load())),
                op=ast.FloorDiv(),
                right=ast.Constant(value=magnitude),
            )
        else:
            value = ast.BinOp(
                left=ast.Name(id=name, ctx=ast.Load()),
                op=ast.Add(),
                right=ast.BinOp(
                    left=ast.Constant(value=magnitude),
                    op=ast.Mult(),
                    right=ast.BinOp(
                        left=ast.UnaryOp(op=ast.USub(), operand=ast.Name(id=name, ctx=ast.Load())),
                        op=ast.FloorDiv(),
                        right=ast.Constant(value=magnitude),
                    ),
                ),
            )
        replacement = ast.Assign(targets=[ast.Name(id=name, ctx=ast.Store())], value=value)
        return ast.copy_location(ast.fix_missing_locations(replacement), node)


def _lower_nagini_expression(expression: ast.expr) -> ast.expr:
    lowered = _NaginiLowerer().visit(copy.deepcopy(expression))
    if not isinstance(lowered, ast.expr):
        msg = "Nagini lowering produced a non-expression"
        raise HarnessError(msg)
    return ast.fix_missing_locations(lowered)


def _has_old_call(expressions: tuple[str, ...]) -> bool:
    for expression in expressions:
        for node in ast.walk(_parse_expression(expression)):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "old":
                return True
    return False


def _has_old_expr_call(expressions: tuple[str, ...]) -> bool:
    for expression in expressions:
        for node in ast.walk(_parse_expression(expression)):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Name)
                and node.func.id == "old"
                and (len(node.args) != 1 or not isinstance(node.args[0], ast.Name))
            ):
                return True
    return False


def _has_named_call(expressions: tuple[str, ...], names: frozenset[str]) -> bool:
    return any(
        isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in names
        for expression in expressions
        for node in ast.walk(_parse_expression(expression))
    )


def _all_expressions(clauses: _Clauses) -> tuple[str, ...]:
    values: list[str] = [
        *clauses.requires,
        *clauses.ensures,
        *clauses.class_invariants,
        *clauses.prologue_variants,
    ]
    for items in clauses.invariants.values():
        values.extend(items)
    for items in clauses.loop_variants.values():
        values.extend(items)
    return tuple(values)


def old_expr_used(obligation: dict[str, Any]) -> bool:
    """Return whether any ensures clause uses old(...) on a non-parameter expression."""
    return _has_old_expr_call(_all_expressions(_parse_clauses(obligation)))


def _structural_info(  # noqa: C901 - structural gate aggregation
    node: ast.FunctionDef, clauses: _Clauses, obligation: dict[str, Any]
) -> StructuralInfo:
    features = set(obligation_features(obligation))
    class_invariants = clauses.class_invariants
    effective_requires = clauses.requires + (class_invariants if node.name != "__init__" else ())
    effective_ensures = clauses.ensures + class_invariants
    annotations = [*(arg.annotation for arg in node.args.args), node.returns]
    has_float = any(
        isinstance(annotation, ast.Name) and annotation.id == "float"
        for annotation in annotations
        if annotation is not None
    )
    body_clone = copy.deepcopy(node)
    body_clone.decorator_list = []
    body_clone.body = _strip_clauses_in_body(body_clone.body)
    all_expr_strings = _all_expressions(clauses)
    contract_exprs: list[ast.expr] = []
    for expression in all_expr_strings:
        try:
            contract_exprs.append(_parse_expression(expression))
        except HarnessError:
            continue
    sources: list[ast.AST] = [body_clone, *contract_exprs]
    for source in sources:
        for child in ast.walk(source):
            if _may_produce_float(child):
                has_float = True
    loops = any(isinstance(child, (ast.For, ast.While, ast.AsyncFor)) for child in ast.walk(body_clone))
    unknown_call = False
    recursive = False
    for child in ast.walk(body_clone):
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name):
            if child.func.id == node.name:
                recursive = True
            elif child.func.id not in _ALLOWED_CALLS:
                unknown_call = True
    has_division = any(
        isinstance(child, (ast.Div, ast.FloorDiv, ast.Mod)) for source in sources for child in ast.walk(source)
    )
    int_params = frozenset(
        arg.arg for arg in node.args.args if isinstance(arg.annotation, ast.Name) and arg.annotation.id == "int"
    )
    guarded_params = _positive_guarded_params(clauses.requires, int_params)
    rebound_names = _rebound_names(node) | _nested_argument_names(node)
    has_old = _has_old_call(all_expr_strings)
    has_old_expr = _has_old_expr_call(all_expr_strings)
    has_quantifiers = _has_named_call(all_expr_strings, frozenset({"forall", "exists"})) or ("quantifiers" in features)
    has_typed = _has_named_call(all_expr_strings, frozenset({"typed"})) or "typed_literals" in features
    has_invariants = bool(clauses.invariants or clauses.class_invariants or "loop_invariants" in features)
    has_variants = bool(clauses.loop_variants or clauses.prologue_variants or "variants" in features)
    has_methods = "methods" in features
    has_classes = "classes" in features
    has_structs = "structs" in features
    has_pure_calls = "pure_calls" in features
    if loops:
        features.add("loops")
    if recursive:
        features.add("recursion")
    return StructuralInfo(
        name=node.name,
        requires=effective_requires,
        ensures=effective_ensures,
        has_old=has_old,
        has_float=has_float,
        has_imports=False,
        structurally_total=not unknown_call,
        has_division=has_division,
        has_string=_uses_strings(node, sources),
        has_min_max=_uses_min_max(sources),
        has_true_division=_uses_true_division(sources),
        nagini_unsafe_arithmetic=_nagini_unsafe_arithmetic(sources, guarded_params, rebound_names),
        nagini_unsafe_min_max=_nagini_unsafe_min_max(sources, int_params),
        has_old_expr=has_old_expr,
        has_quantifiers=has_quantifiers,
        has_typed=has_typed,
        has_loops=loops or "loops" in features,
        has_invariants=has_invariants,
        has_variants=has_variants,
        has_methods=has_methods,
        has_classes=has_classes,
        has_structs=has_structs,
        has_pure_calls=has_pure_calls,
        features=tuple(sorted(features)),
    )


def _substitute_name(node: ast.expr, name: str, replacement: ast.expr) -> ast.expr:
    class Substituter(ast.NodeTransformer):
        @override
        def visit_Name(self, node: ast.Name) -> ast.AST:
            if node.id == name and isinstance(node.ctx, ast.Load):
                return copy.deepcopy(replacement)
            return node

    substituted = Substituter().visit(copy.deepcopy(node))
    if not isinstance(substituted, ast.expr):
        msg = "let substitution produced a non-expression"
        raise HarnessError(msg)
    return ast.fix_missing_locations(substituted)


class _V2ExpressionLowerer(ast.NodeTransformer):
    def __init__(self, mode: str) -> None:
        self.mode = mode

    @override
    def visit_Call(self, node: ast.Call) -> ast.AST:  # noqa: C901, PLR0911, PLR0912, PLR0915 - v2 lowering
        if isinstance(node.func, ast.Name):
            name = node.func.id
            if name == "result":
                if node.keywords or len(node.args) > 1:
                    msg = "result(...) takes zero or one type argument"
                    raise HarnessError(msg)
                return ast.copy_location(ast.Name(id="result", ctx=ast.Load()), node)
            if name == "typed":
                if node.keywords or len(node.args) != _TYPED_ARITY:
                    msg = "typed(...) takes exactly two arguments"
                    raise HarnessError(msg)
                lowered = self.visit(copy.deepcopy(node.args[0]))
                if not isinstance(lowered, ast.expr):
                    msg = "typed(...) lowering produced a non-expression"
                    raise HarnessError(msg)
                return ast.copy_location(lowered, node)
            if name == "old":
                if node.keywords or len(node.args) != 1:
                    msg = "old(...) takes exactly one argument"
                    raise HarnessError(msg)
                lowered_arg = self.visit(copy.deepcopy(node.args[0]))
                if not isinstance(lowered_arg, ast.expr):
                    msg = "old(...) lowering produced a non-expression"
                    raise HarnessError(msg)
                target = "Old" if self.mode == "nagini" else "old"
                return ast.copy_location(
                    ast.Call(func=ast.Name(id=target, ctx=ast.Load()), args=[lowered_arg], keywords=[]), node
                )
            if name in {"forall", "exists"}:
                if node.keywords or len(node.args) != _QUANTIFIER_ARITY:
                    msg = f"{name}(...) takes exactly two arguments"
                    raise HarnessError(msg)
                domain = copy.deepcopy(node.args[0])
                lam = node.args[1]
                if not isinstance(lam, ast.Lambda) or len(lam.args.args) != 1:
                    msg = f"{name}(...) requires a single-binder lambda"
                    raise HarnessError(msg)
                body = self.visit(copy.deepcopy(lam.body))
                if not isinstance(body, ast.expr):
                    msg = f"{name}(...) lowering produced a non-expression body"
                    raise HarnessError(msg)
                new_lam = ast.Lambda(args=copy.deepcopy(lam.args), body=body)
                target = ("Forall" if name == "forall" else "Exists") if self.mode == "nagini" else name
                return ast.copy_location(
                    ast.Call(func=ast.Name(id=target, ctx=ast.Load()), args=[domain, new_lam], keywords=[]), node
                )
            if name in {"implies", "iff"}:
                if node.keywords or len(node.args) != _QUANTIFIER_ARITY:
                    msg = f"{name}(...) takes exactly two arguments"
                    raise HarnessError(msg)
                left = self.visit(copy.deepcopy(node.args[0]))
                right = self.visit(copy.deepcopy(node.args[1]))
                if not isinstance(left, ast.expr) or not isinstance(right, ast.expr):
                    msg = f"{name}(...) lowering produced a non-expression"
                    raise HarnessError(msg)
                if name == "implies":
                    result: ast.expr = ast.BoolOp(op=ast.Or(), values=[ast.UnaryOp(op=ast.Not(), operand=left), right])
                else:
                    result = ast.Compare(left=left, ops=[ast.Eq()], comparators=[right])
                return ast.copy_location(ast.fix_missing_locations(result), node)
            if name == "let":
                if node.keywords or len(node.args) != _LET_ARITY:
                    msg = "let(...) takes exactly three arguments"
                    raise HarnessError(msg)
                value = self.visit(copy.deepcopy(node.args[0]))
                if not isinstance(value, ast.expr):
                    msg = "let(...) lowering produced a non-expression value"
                    raise HarnessError(msg)
                lam = node.args[2]
                if not isinstance(lam, ast.Lambda) or len(lam.args.args) != 1:
                    msg = "let(...) requires a single-binder lambda"
                    raise HarnessError(msg)
                body = self.visit(copy.deepcopy(lam.body))
                if not isinstance(body, ast.expr):
                    msg = "let(...) lowering produced a non-expression body"
                    raise HarnessError(msg)
                binder = lam.args.args[0].arg
                return ast.copy_location(_substitute_name(body, binder, value), node)
        return self.generic_visit(node)


def _translate_expression(expression: str, mode: str) -> ast.expr:
    parsed = _parse_expression(expression)
    lowered = _V2ExpressionLowerer(mode).visit(copy.deepcopy(parsed))
    if not isinstance(lowered, ast.expr):
        msg = "v2 expression lowering produced a non-expression"
        raise HarnessError(msg)
    return ast.fix_missing_locations(lowered)


def _translate_expressions(expressions: tuple[str, ...], mode: str) -> list[ast.expr]:
    return [_translate_expression(expression, mode) for expression in expressions]


def _apply_loop_constructs(clone: ast.FunctionDef, clauses: _Clauses, mode: str) -> ast.FunctionDef:
    if mode != "nagini":
        return clone
    if clauses.loop_variants or clauses.prologue_variants:
        msg = "Nagini does not encode termination variants; obligation is unsupported"
        raise HarnessError(msg)
    counter = [0]

    def add_loop_contracts(loop: ast.While | ast.For) -> None:
        index = counter[0]
        counter[0] += 1
        head: list[ast.stmt] = []
        for expression in clauses.invariants.get(index, ()):
            lowered = _lower_nagini_expression(_translate_expression(expression, "nagini"))
            head.append(
                ast.Expr(
                    value=ast.Call(
                        func=ast.Name(id="Invariant", ctx=ast.Load()),
                        args=[lowered],
                        keywords=[],
                    )
                )
            )
        loop.body = head + loop.body
        walk_statements(loop.body[len(head) :])
        walk_statements(loop.orelse)

    def walk_statements(statements: list[ast.stmt]) -> None:
        for statement in statements:
            if isinstance(statement, (ast.While, ast.For)):
                add_loop_contracts(statement)
            elif isinstance(statement, ast.If):
                walk_statements(statement.body)
                walk_statements(statement.orelse)

    walk_statements(clone.body)
    return clone


def _apply_crosshair(  # noqa: C901 - snapshot and rewrite
    clone: ast.FunctionDef,
    requires: tuple[str, ...],
    ensures: tuple[str, ...],
    params: set[str],
) -> ast.FunctionDef:
    require_exprs = _translate_expressions(requires, "crosshair")
    ensure_exprs = _translate_expressions(ensures, "crosshair")
    prefix: list[ast.stmt] = [ast.Assert(test=expr, msg=None) for expr in require_exprs]
    old_nodes: dict[str, ast.expr] = {}
    old_order: list[str] = []

    class CrosshairRewriter(ast.NodeTransformer):
        @override
        def visit_Name(self, node: ast.Name) -> ast.AST:
            if node.id == "result":
                return ast.copy_location(ast.Name(id="_pyprove_result", ctx=ast.Load()), node)
            return node

        @override
        def visit_Call(self, node: ast.Call) -> ast.AST:
            if isinstance(node.func, ast.Name) and node.func.id == "old" and len(node.args) == 1:
                key = ast.unparse(node.args[0])
                if key not in old_nodes:
                    old_nodes[key] = copy.deepcopy(node.args[0])
                    old_order.append(key)
                name = f"_pyprove_old_{old_order.index(key)}"
                return ast.copy_location(ast.Name(id=name, ctx=ast.Load()), node)
            return self.generic_visit(node)

    rewriter = CrosshairRewriter()
    ensure_nodes: list[ast.expr] = []
    for expression in ensure_exprs:
        rewritten = rewriter.visit(copy.deepcopy(expression))
        if not isinstance(rewritten, ast.expr):
            msg = "crosshair ensures lowering produced a non-expression"
            raise HarnessError(msg)
        ensure_nodes.append(ast.fix_missing_locations(rewritten))
    prefix.extend(
        ast.Assign(
            targets=[ast.Name(id=f"_pyprove_old_{index}", ctx=ast.Store())],
            value=old_nodes[key],
        )
        for index, key in enumerate(old_order)
    )
    del params
    return_rewriter = _ReturnRewriter(ensure_nodes)
    rewritten_body: list[ast.stmt] = []
    for statement in clone.body:
        rewritten = return_rewriter.visit(statement)
        if isinstance(rewritten, list):
            rewritten_body.extend(rewritten)
        elif rewritten is not None:
            rewritten_body.append(rewritten)
    clone.body = prefix + rewritten_body
    return clone


def _apply_esbmc(
    clone: ast.FunctionDef,
    requires: tuple[str, ...],
    ensures: tuple[str, ...],
    params: set[str],
) -> ast.FunctionDef:
    require_exprs = _translate_expressions(requires, "esbmc")
    ensure_exprs = _translate_expressions(ensures, "esbmc")
    prefix = [
        ast.Expr(
            value=ast.Call(
                func=ast.Name(id="__ESBMC_requires", ctx=ast.Load()),
                args=[expression],
                keywords=[],
            )
        )
        for expression in require_exprs
    ]
    prefix.extend(
        ast.Expr(
            value=ast.Call(
                func=ast.Name(id="__ESBMC_ensures", ctx=ast.Load()),
                args=[
                    _replace_result_and_old(
                        expression,
                        result_name="__ESBMC_return_value",
                        old_style="plain",
                        params=params,
                    )
                ],
                keywords=[],
            )
        )
        for expression in ensure_exprs
    )
    clone.body = prefix + clone.body
    return clone


def _apply_touchstone(clone: ast.FunctionDef, requires: tuple[str, ...], ensures: tuple[str, ...]) -> ast.FunctionDef:
    require_exprs = _translate_expressions(requires, "touchstone")
    ensure_exprs = _translate_expressions(ensures, "touchstone")
    decorators: list[ast.expr] = [
        ast.Call(
            func=ast.Name(id="require", ctx=ast.Load()), args=[ast.Constant(value=ast.unparse(expression))], keywords=[]
        )
        for expression in require_exprs
    ]
    decorators.extend(
        ast.Call(
            func=ast.Name(id="ensure", ctx=ast.Load()), args=[ast.Constant(value=ast.unparse(expression))], keywords=[]
        )
        for expression in ensure_exprs
    )
    clone.decorator_list = decorators
    return clone


def _apply_nagini(
    clone: ast.FunctionDef,
    requires: tuple[str, ...],
    ensures: tuple[str, ...],
    params: set[str],
) -> ast.FunctionDef:
    lowered_clone = _NaginiLowerer().visit(clone)
    if not isinstance(lowered_clone, ast.FunctionDef):
        msg = "Nagini lowering produced an invalid function"
        raise HarnessError(msg)
    clone = lowered_clone
    prefix: list[ast.stmt] = []
    for expression in requires:
        lowered = _lower_nagini_expression(_translate_expression(expression, "nagini"))
        prefix.append(
            ast.Expr(value=ast.Call(func=ast.Name(id="Requires", ctx=ast.Load()), args=[lowered], keywords=[]))
        )
    for expression in ensures:
        translated = _translate_expression(expression, "nagini")
        replaced = _replace_result_and_old(translated, result_name="Result", old_style="call", params=params)
        lowered = _lower_nagini_expression(replaced)
        prefix.append(
            ast.Expr(value=ast.Call(func=ast.Name(id="Ensures", ctx=ast.Load()), args=[lowered], keywords=[]))
        )
    clone.body = prefix + clone.body
    return clone


def _apply_mode(
    clone: ast.FunctionDef,
    *,
    mode: str,
    requires: tuple[str, ...],
    ensures: tuple[str, ...],
    params: set[str],
) -> ast.FunctionDef:
    if mode == "crosshair":
        return _apply_crosshair(clone, requires, ensures, params)
    if mode == "esbmc":
        return _apply_esbmc(clone, requires, ensures, params)
    if mode == "touchstone":
        return _apply_touchstone(clone, requires, ensures)
    if mode == "nagini":
        return _apply_nagini(clone, requires, ensures, params)
    if mode == "plain":
        return clone
    msg = f"unknown harness mode {mode!r}"
    raise HarnessError(msg)


def _decorator_name(node: ast.expr) -> str | None:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _strip_clause_expression(node: ast.stmt) -> bool:
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        return False
    func = node.value.func
    name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
    return name in {"requires", "ensures", "invariant", "variant"}


def _strip_clauses_in_body(body: list[ast.stmt]) -> list[ast.stmt]:
    kept: list[ast.stmt] = []
    for statement in body:
        if _strip_clause_expression(statement):
            continue
        if isinstance(statement, (ast.While, ast.For, ast.If)):
            statement.body = _strip_clauses_in_body(statement.body)
            statement.orelse = _strip_clauses_in_body(statement.orelse)
        elif isinstance(statement, (ast.FunctionDef, ast.ClassDef)):
            statement.body = _strip_clauses_in_body(statement.body)
        kept.append(statement)
    return kept


def _clean_module(  # noqa: C901, PLR0912, PLR0913, PLR0915 - module cleanup
    tree: ast.Module,
    *,
    target_name: str,
    class_name: str | None,
    method_kind: str | None,
    mode: str,
    clauses: _Clauses,
) -> tuple[ast.Module, bool]:
    if class_name is not None and (mode != "nagini" or method_kind != "instance"):
        msg = f"method obligations are unsupported for {mode} harnesses"
        raise HarnessError(msg)
    if class_name is not None and clauses.class_invariants and mode != "nagini":
        msg = f"class invariants are unsupported for {mode} harnesses"
        raise HarnessError(msg)
    new_body: list[ast.stmt] = []
    has_imports = False
    for raw_node in tree.body:
        if isinstance(raw_node, ast.ImportFrom):
            if raw_node.module in {"pyprove", "__future__"}:
                continue
            has_imports = True
            new_body.append(copy.deepcopy(raw_node))
            continue
        if isinstance(raw_node, ast.Import):
            if any(alias.name == "pyprove" or alias.name.startswith("pyprove.") for alias in raw_node.names):
                continue
            has_imports = True
            new_body.append(copy.deepcopy(raw_node))
            continue
        if isinstance(raw_node, ast.FunctionDef):
            clone = copy.deepcopy(raw_node)
            clone.decorator_list = [
                decorator
                for decorator in clone.decorator_list
                if _decorator_name(decorator) not in {"pyprove", "requires", "ensures"}
            ]
            clone.body = _strip_clauses_in_body(clone.body)
            if class_name is None and clone.name == target_name:
                requires = clauses.requires
                ensures = clauses.ensures
                params = {arg.arg for arg in clone.args.args}
                clone = _apply_mode(clone, mode=mode, requires=requires, ensures=ensures, params=params)
                clone = _apply_loop_constructs(clone, clauses, mode)
            new_body.append(clone)
            continue
        if isinstance(raw_node, ast.ClassDef):
            clone_class = copy.deepcopy(raw_node)
            clone_class.decorator_list = [
                decorator
                for decorator in clone_class.decorator_list
                if _decorator_name(decorator) not in {"pyprove", "requires", "ensures"}
            ]
            clone_class.body = _strip_clauses_in_body(clone_class.body)
            if class_name is not None and clone_class.name == class_name:
                for index, member in enumerate(clone_class.body):
                    if not isinstance(member, ast.FunctionDef) or member.name != target_name:
                        continue
                    method = copy.deepcopy(member)
                    method.decorator_list = [
                        decorator
                        for decorator in method.decorator_list
                        if _decorator_name(decorator) not in {"pyprove", "requires", "ensures"}
                    ]
                    requires = clauses.requires + (clauses.class_invariants if target_name != "__init__" else ())
                    ensures = clauses.ensures + clauses.class_invariants
                    params = {arg.arg for arg in method.args.args}
                    method = _apply_mode(method, mode=mode, requires=requires, ensures=ensures, params=params)
                    method = _apply_loop_constructs(method, clauses, mode)
                    clone_class.body[index] = method
            new_body.append(clone_class)
            continue
        if isinstance(raw_node, ast.AsyncFunctionDef):
            continue
        new_body.append(copy.deepcopy(raw_node))
    module = ast.Module(body=new_body, type_ignores=[])
    ast.fix_missing_locations(module)
    return module, has_imports


def _source_from_obligation(obligation: dict[str, Any], project_root: Path) -> tuple[str, ast.Module]:
    source = obligation.get("source", {})
    file_name = str(source.get("file", ""))
    path = project_root / file_name
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        msg = f"cannot read source {path}: {exc}"
        raise HarnessError(msg) from exc
    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError as exc:
        msg = f"cannot parse source {path}: {exc}"
        raise HarnessError(msg) from exc
    return text, tree


def _find_target_node(
    tree: ast.Module,
    *,
    target_name: str,
    class_name: str | None,
) -> ast.FunctionDef:
    if class_name is None:
        return _find_function(tree, target_name)
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == class_name]
    if not classes:
        msg = f"class {class_name!r} was not found in the source module"
        raise HarnessError(msg)
    if len(classes) > 1:
        msg = f"class {class_name!r} is ambiguous in the source module"
        raise HarnessError(msg)
    methods = [node for node in classes[0].body if isinstance(node, ast.FunctionDef) and node.name == target_name]
    if not methods:
        msg = f"method {class_name}.{target_name} was not found in the source module"
        raise HarnessError(msg)
    if len(methods) > 1:
        msg = f"method {class_name}.{target_name} is ambiguous in the source module"
        raise HarnessError(msg)
    return methods[0]


def build_harness(
    obligation: dict[str, Any],
    project_root: Path,
    *,
    mode: str,
) -> tuple[str, StructuralInfo]:
    """Build the source text and structural info for one adapter harness."""
    _text, tree = _source_from_obligation(obligation, project_root)
    item_path = str(obligation.get("item_path", ""))
    target_name = item_path.rsplit(".", 1)[-1]
    raw_class = obligation.get("class_name")
    class_name = raw_class if isinstance(raw_class, str) else None
    raw_method_kind = obligation.get("method_kind")
    method_kind = raw_method_kind if isinstance(raw_method_kind, str) else None
    clauses = _parse_clauses(obligation)
    target_node = _find_target_node(tree, target_name=target_name, class_name=class_name)
    info = _structural_info(target_node, clauses, obligation)
    if mode != "nagini" and (clauses.invariants or clauses.loop_variants or clauses.prologue_variants):
        msg = f"loops, invariants and variants are unsupported for {mode} harnesses"
        raise HarnessError(msg)
    module, has_imports = _clean_module(
        tree,
        target_name=target_name,
        class_name=class_name,
        method_kind=method_kind,
        mode=mode,
        clauses=clauses,
    )
    info = replace(info, has_imports=has_imports)
    if mode == "nagini":
        module.body.insert(
            0,
            ast.ImportFrom(
                module="nagini_contracts.contracts",
                names=[
                    ast.alias(name=name)
                    for name in ("Requires", "Ensures", "Result", "Old", "Forall", "Exists", "Invariant")
                ],
                level=0,
            ),
        )
        ast.fix_missing_locations(module)
    return ast.unparse(module) + "\n", info
