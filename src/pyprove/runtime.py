"""Opt-in v2 runtime contract checks using a restricted AST evaluator."""

from __future__ import annotations

import ast
import inspect
import operator
import textwrap
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, cast

from pyprove.contracts import ClauseKind, ContractBundle, ContractClause
from pyprove.grammar import (
    ContractSyntaxError,
    PureCall,
    SpecContext,
    TypeInfo,
    parse_spec_expression,
    parse_type_node,
)
from pyprove.spec import get_pyprove_target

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
    ast.In: lambda left, right: left in right,
    ast.NotIn: lambda left, right: left not in right,
}
_SAFE_CALLS = {"abs": abs, "min": min, "max": max, "len": len, "range": range}
_CLAUSE_NAMES = frozenset({"requires", "ensures", "invariant", "variant"})
_METHOD_CHECK_ERROR = "method/class runtime contracts are not modeled by the runtime checker"
_HEAP_ERROR = "attribute access is not modeled by the runtime checker"
_LOOP_ERROR = "loop invariants and variants are not evaluated by the runtime checker"


class ContractViolation(AssertionError):  # noqa: N818 - existing public exception name
    """Raised when an opt-in runtime contract check fails."""


class ContractEvaluationError(ValueError):
    """Raised when a validated contract expression cannot be evaluated safely."""


@dataclass(slots=True)
class _EvalContext:
    env: dict[str, Any]
    old_env: dict[str, Any] | None
    result_value: Any = None
    result_available: bool = False
    pure_calls: Mapping[str, Callable[..., Any]] = field(default_factory=dict)
    allow_range: bool = False


def _evaluate_unary(node: ast.UnaryOp, context: _EvalContext) -> Any:
    operation = _UNARY_OPS.get(type(node.op))
    if operation is None:
        msg = f"unsupported unary operator {type(node.op).__name__}"
        raise ContractEvaluationError(msg)
    return operation(_evaluate_node(node.operand, context))


def _evaluate_binary(node: ast.BinOp, context: _EvalContext) -> Any:
    operation = _BINARY_OPS.get(type(node.op))
    if operation is None:
        msg = f"unsupported binary operator {type(node.op).__name__}"
        raise ContractEvaluationError(msg)
    return operation(
        _evaluate_node(node.left, context),
        _evaluate_node(node.right, context),
    )


def _evaluate_boolop(node: ast.BoolOp, context: _EvalContext) -> Any:
    if isinstance(node.op, ast.And):
        result: Any = True
        for value in node.values:
            result = _evaluate_node(value, context)
            if not result:
                return result
        return result
    if isinstance(node.op, ast.Or):
        result = False
        for value in node.values:
            result = _evaluate_node(value, context)
            if result:
                return result
        return result
    msg = f"unsupported boolean operator {type(node.op).__name__}"
    raise ContractEvaluationError(msg)


def _evaluate_compare(node: ast.Compare, context: _EvalContext) -> bool:
    left = _evaluate_node(node.left, context)
    for operation_node, comparator in zip(node.ops, node.comparators, strict=True):
        operation = _COMPARE_OPS.get(type(operation_node))
        if operation is None:
            msg = f"unsupported comparison operator {type(operation_node).__name__}"
            raise ContractEvaluationError(msg)
        right = _evaluate_node(comparator, context)
        if not operation(left, right):
            return False
        left = right
    return True


def _evaluate_sequence(node: ast.List | ast.Tuple | ast.Set, context: _EvalContext) -> Any:
    values = [_evaluate_node(element, context) for element in node.elts]
    if isinstance(node, ast.List):
        return values
    if isinstance(node, ast.Tuple):
        return tuple(values)
    return set(values)


def _evaluate_dict(node: ast.Dict, context: _EvalContext) -> dict[Any, Any]:
    result: dict[Any, Any] = {}
    for key, value in zip(node.keys, node.values, strict=True):
        if key is None:
            msg = "dictionary unpacking is not supported"
            raise ContractEvaluationError(msg)
        result[_evaluate_node(key, context)] = _evaluate_node(value, context)
    return result


def _evaluate_slice(node: ast.expr, context: _EvalContext) -> Any:
    if isinstance(node, ast.Slice):
        lower = None if node.lower is None else _evaluate_node(node.lower, context)
        upper = None if node.upper is None else _evaluate_node(node.upper, context)
        step = None if node.step is None else _evaluate_node(node.step, context)
        return slice(lower, upper, step)
    if isinstance(node, ast.Tuple):
        return tuple(_evaluate_slice(element, context) for element in node.elts)
    return _evaluate_node(node, context)


def _evaluate_subscript(node: ast.Subscript, context: _EvalContext) -> Any:
    container = _evaluate_node(node.value, context)
    index = _evaluate_slice(node.slice, context)
    try:
        return container[index]
    except (IndexError, KeyError, TypeError) as exc:
        msg = f"invalid contract subscript: {exc}"
        raise ContractEvaluationError(msg) from exc


def _runtime_type(node: ast.expr) -> TypeInfo:
    try:
        return parse_type_node(node, classes={})
    except ContractSyntaxError as exc:
        msg = f"unsupported runtime type: {exc}"
        raise ContractEvaluationError(msg) from exc


def _check_runtime_type(  # noqa: C901, PLR0911, PLR0912, PLR0915 - type checker
    value: Any, type_info: TypeInfo
) -> None:
    base = type_info.base
    if base == "int":
        if type(value) is not int:
            msg = f"typed value {value!r} is not int"
            raise ContractEvaluationError(msg)
        return
    if base == "float":
        if type(value) is not float:
            msg = f"typed value {value!r} is not float"
            raise ContractEvaluationError(msg)
        return
    if base == "bool":
        if not isinstance(value, bool):
            msg = f"typed value {value!r} is not bool"
            raise ContractEvaluationError(msg)
        return
    if base == "str":
        if not isinstance(value, str):
            msg = f"typed value {value!r} is not str"
            raise ContractEvaluationError(msg)
        return
    if base == "None":
        if value is not None:
            msg = f"typed value {value!r} is not None"
            raise ContractEvaluationError(msg)
        return
    if base == "Optional":
        if value is None:
            return
        _check_runtime_type(value, type_info.args[0])
        return
    if base == "union":
        if not any(_matches_runtime_type(value, item) for item in type_info.args):
            msg = f"typed value {value!r} does not match {type_info.canonical}"
            raise ContractEvaluationError(msg)
        return
    if base == "list":
        if not isinstance(value, list):
            msg = f"typed value {value!r} is not a list"
            raise ContractEvaluationError(msg)
        for element in value:
            _check_runtime_type(element, type_info.args[0])
        return
    if base == "set":
        if not isinstance(value, set):
            msg = f"typed value {value!r} is not a set"
            raise ContractEvaluationError(msg)
        for element in value:
            _check_runtime_type(element, type_info.args[0])
        return
    if base == "dict":
        if not isinstance(value, dict):
            msg = f"typed value {value!r} is not a dict"
            raise ContractEvaluationError(msg)
        for key, item in value.items():
            _check_runtime_type(key, type_info.args[0])
            _check_runtime_type(item, type_info.args[1])
        return
    if base == "tuple":
        if not isinstance(value, tuple):
            msg = f"typed value {value!r} is not a tuple"
            raise ContractEvaluationError(msg)
        if type_info.canonical.endswith(", ...]"):
            for element in value:
                _check_runtime_type(element, type_info.args[0])
            return
        if len(value) != len(type_info.args):
            msg = f"typed tuple {value!r} has the wrong length"
            raise ContractEvaluationError(msg)
        for element, expected in zip(value, type_info.args, strict=True):
            _check_runtime_type(element, expected)
        return
    msg = f"runtime type check for {type_info.canonical!r} is not modeled"
    raise ContractEvaluationError(msg)


def _matches_runtime_type(value: Any, type_info: TypeInfo) -> bool:
    try:
        _check_runtime_type(value, type_info)
    except ContractEvaluationError:
        return False
    return True


def _lambda_parts(node: ast.expr, helper: str) -> tuple[str, ast.expr]:
    if not isinstance(node, ast.Lambda):
        msg = f"{helper}(...) requires a lambda binder"
        raise ContractEvaluationError(msg)
    args = node.args
    if (
        len(args.args) != 1
        or args.posonlyargs
        or args.kwonlyargs
        or args.vararg is not None
        or args.kwarg is not None
        or args.defaults
        or args.kw_defaults
    ):
        msg = f"{helper}(...) requires a lambda with one plain binder"
        raise ContractEvaluationError(msg)
    return args.args[0].arg, node.body


def _is_runtime_type_domain(node: ast.expr, env: Mapping[str, Any]) -> bool:
    if isinstance(node, ast.Constant):
        return node.value is None
    if isinstance(node, ast.Name):
        return node.id not in env and node.id in {
            "int",
            "float",
            "bool",
            "str",
            "None",
            "list",
            "set",
            "dict",
            "tuple",
            "Optional",
        }
    if isinstance(node, ast.Subscript):
        return _is_runtime_type_domain(node.value, env)
    return isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr)


def _evaluate_quantifier(name: str, args: list[ast.expr], context: _EvalContext) -> bool:
    if len(args) != 2:  # noqa: PLR2004 - helper arity
        msg = f"{name}(...) takes exactly two arguments"
        raise ContractEvaluationError(msg)
    domain_node = args[0]
    if _is_runtime_type_domain(domain_node, context.env):
        msg = f"{name}(...) over a type domain is unbounded and unsupported at runtime"
        raise ContractEvaluationError(msg)
    domain_context = _EvalContext(
        env=dict(context.env),
        old_env=None,
        pure_calls=context.pure_calls,
        allow_range=True,
    )
    domain = _evaluate_node(domain_node, domain_context)
    binder, body = _lambda_parts(args[1], name)
    try:
        iterator = iter(domain)
    except TypeError as exc:
        msg = f"{name}(...) domain is not finite iterable: {exc}"
        raise ContractEvaluationError(msg) from exc
    results: list[bool] = []
    for item in iterator:
        child_env = dict(context.env)
        child_env[binder] = item
        child = _EvalContext(
            env=child_env,
            old_env=context.old_env,
            result_value=context.result_value,
            result_available=context.result_available,
            pure_calls=context.pure_calls,
        )
        results.append(bool(_evaluate_node(body, child)))
        if name == "forall" and not results[-1]:
            return False
        if name == "exists" and results[-1]:
            return True
    return name == "forall"


def _check_old_node(node: ast.expr) -> None:
    for child in ast.walk(node):
        if isinstance(child, ast.Attribute):
            msg = f"old(...) {_HEAP_ERROR}"
            raise ContractEvaluationError(msg)
        if isinstance(child, ast.Subscript):
            msg = "old(...) over subscripted/mutable state is not modeled by the runtime checker"
            raise ContractEvaluationError(msg)
        if (
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Name)
            and child.func.id != "len"
            and child.func.id not in {"abs", "min", "max"}
        ):
            msg = f"old(...) call {child.func.id!r} is not modeled by the runtime checker"
            raise ContractEvaluationError(msg)


def _evaluate_helper(  # noqa: C901, PLR0911, PLR0912 - helper dispatch
    name: str, args: list[ast.expr], context: _EvalContext
) -> Any:
    if name == "old":
        if context.old_env is None:
            msg = "'old(...)' is only available in ensures clauses"
            raise ContractEvaluationError(msg)
        if len(args) != 1:
            msg = "old(...) takes exactly one argument"
            raise ContractEvaluationError(msg)
        _check_old_node(args[0])
        old_context = _EvalContext(env=dict(context.old_env), old_env=None, pure_calls=context.pure_calls)
        return _evaluate_node(args[0], old_context)
    if name == "result":
        if not context.result_available:
            msg = "'result()' is only available in ensures clauses"
            raise ContractEvaluationError(msg)
        if len(args) > 1:
            msg = "result(...) takes zero or one type argument"
            raise ContractEvaluationError(msg)
        if args:
            _check_runtime_type(context.result_value, _runtime_type(args[0]))
        return context.result_value
    if name == "typed":
        if len(args) != 2:  # noqa: PLR2004 - helper arity
            msg = "typed(...) takes exactly two arguments"
            raise ContractEvaluationError(msg)
        value = _evaluate_node(args[0], context)
        _check_runtime_type(value, _runtime_type(args[1]))
        return value
    if name == "let":
        if len(args) != 3:  # noqa: PLR2004 - helper arity
            msg = "let(...) takes exactly three arguments"
            raise ContractEvaluationError(msg)
        value = _evaluate_node(args[0], context)
        _check_runtime_type(value, _runtime_type(args[1]))
        binder, body = _lambda_parts(args[2], "let")
        child_env = dict(context.env)
        child_env[binder] = value
        child = _EvalContext(
            env=child_env,
            old_env=context.old_env,
            result_value=context.result_value,
            result_available=context.result_available,
            pure_calls=context.pure_calls,
        )
        return _evaluate_node(body, child)
    if name in {"forall", "exists"}:
        return _evaluate_quantifier(name, args, context)
    if name == "implies":
        if len(args) != 2:  # noqa: PLR2004 - helper arity
            msg = "implies(...) takes exactly two arguments"
            raise ContractEvaluationError(msg)
        left = bool(_evaluate_node(args[0], context))
        if not left:
            return True
        return bool(_evaluate_node(args[1], context))
    if name == "iff":
        if len(args) != 2:  # noqa: PLR2004 - helper arity
            msg = "iff(...) takes exactly two arguments"
            raise ContractEvaluationError(msg)
        return bool(_evaluate_node(args[0], context)) == bool(_evaluate_node(args[1], context))
    msg = f"unsupported runtime helper {name!r}"
    raise ContractEvaluationError(msg)


def _evaluate_call(node: ast.Call, context: _EvalContext) -> Any:
    if not isinstance(node.func, ast.Name):
        msg = "only direct safe or helper calls are allowed"
        raise ContractEvaluationError(msg)
    if node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
        msg = "keyword and starred calls are not allowed"
        raise ContractEvaluationError(msg)
    name = node.func.id
    args = list(node.args)
    if name in {"old", "result", "typed", "let", "forall", "exists", "implies", "iff"}:
        return _evaluate_helper(name, args, context)
    if name in _SAFE_CALLS:
        arguments = [_evaluate_node(arg, context) for arg in args]
        if name == "range" and not context.allow_range:
            msg = "range(...) is only allowed in a finite quantifier domain"
            raise ContractEvaluationError(msg)
        try:
            return _SAFE_CALLS[name](*arguments)
        except (TypeError, ValueError) as exc:
            msg = f"invalid call {name}(...): {exc}"
            raise ContractEvaluationError(msg) from exc
    pure = context.pure_calls.get(name)
    if pure is not None:
        arguments = [_evaluate_node(arg, context) for arg in args]
        try:
            return pure(*arguments)
        except Exception as exc:  # pure callable error becomes evaluation error
            msg = f"pure call {name}(...) failed: {exc}"
            raise ContractEvaluationError(msg) from exc
    msg = f"unsupported contract call {name!r}"
    raise ContractEvaluationError(msg)


def _evaluate_node(node: ast.AST, context: _EvalContext) -> Any:  # noqa: C901, PLR0911, PLR0912 - explicit evaluator dispatch
    if isinstance(node, ast.Expression):
        return _evaluate_node(node.body, context)
    if isinstance(node, ast.Constant):
        if not isinstance(node.value, (bool, int, float, str, type(None))):
            msg = f"unsupported literal type {type(node.value).__name__}"
            raise ContractEvaluationError(msg)
        return node.value
    if isinstance(node, ast.Name):
        if node.id not in context.env:
            msg = f"unknown contract name {node.id!r}"
            raise ContractEvaluationError(msg)
        return context.env[node.id]
    if isinstance(node, ast.List | ast.Tuple | ast.Set):
        return _evaluate_sequence(node, context)
    if isinstance(node, ast.Dict):
        return _evaluate_dict(node, context)
    if isinstance(node, ast.UnaryOp):
        return _evaluate_unary(node, context)
    if isinstance(node, ast.BinOp):
        return _evaluate_binary(node, context)
    if isinstance(node, ast.BoolOp):
        return _evaluate_boolop(node, context)
    if isinstance(node, ast.Compare):
        return _evaluate_compare(node, context)
    if isinstance(node, ast.Call):
        return _evaluate_call(node, context)
    if isinstance(node, ast.Subscript):
        return _evaluate_subscript(node, context)
    if isinstance(node, ast.Attribute):
        msg = _HEAP_ERROR
        raise ContractEvaluationError(msg)
    msg = f"unsupported contract node {type(node).__name__}"
    raise ContractEvaluationError(msg)


def evaluate_contract_expression(  # noqa: PLR0913 - public evaluation API with grammar flags
    expression: str,
    *,
    params: tuple[str, ...] | list[str] | set[str] | frozenset[str],
    values: Mapping[str, Any],
    allow_result: bool = False,
    allow_old: bool = False,
    old_values: Mapping[str, Any] | None = None,
) -> Any:
    """Evaluate one v2 expression without Python eval or arbitrary calls."""
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError as exc:
        msg = f"invalid contract expression: {exc.msg}"
        raise ContractEvaluationError(msg) from exc
    context = SpecContext(
        scope=dict.fromkeys(params, None),
        classes={},
        pure_calls={},
        return_type=None,
        allow_result=allow_result,
        allow_old=allow_old,
    )
    try:
        parsed = parse_spec_expression(tree.body, context=context)
    except ContractSyntaxError as exc:
        msg = f"{exc.code}: {exc}"
        raise ContractEvaluationError(msg) from exc
    env = dict(values)
    old_env = dict(old_values) if allow_old and old_values is not None else None
    result_value = env.get("result") if allow_result else None
    eval_context = _EvalContext(
        env=env,
        old_env=old_env,
        result_value=result_value,
        result_available=allow_result and "result" in env,
    )
    try:
        return _evaluate_node(ast.parse(parsed.canonical, mode="eval"), eval_context)
    except (TypeError, ValueError, ZeroDivisionError, OverflowError, IndexError, KeyError) as exc:
        if isinstance(exc, ContractEvaluationError):
            raise
        msg = f"cannot evaluate contract expression: {exc}"
        raise ContractEvaluationError(msg) from exc


def _decorator_name(node: ast.expr) -> str | None:
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _clause_expr_kind(node: ast.stmt) -> ClauseKind | None:
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        return None
    func = node.value.func
    name = func.id if isinstance(func, ast.Name) else func.attr if isinstance(func, ast.Attribute) else None
    if name in _CLAUSE_NAMES:
        return cast("ClauseKind", name)
    return None


def _find_function_node(tree: ast.Module, name: str) -> ast.FunctionDef:
    matches = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef) and node.name == name]
    if not matches:
        msg = f"cannot find function {name!r} in source"
        raise ContractEvaluationError(msg)
    return matches[0]


def _function_source_node(func: object) -> ast.FunctionDef:
    try:
        source = inspect.getsource(cast("Callable[..., Any]", func))
    except (OSError, TypeError) as exc:
        msg = f"source inspection is required for v2 contracts: {exc}"
        raise ContractEvaluationError(msg) from exc
    try:
        tree = ast.parse(textwrap.dedent(source))
    except SyntaxError as exc:
        msg = f"cannot parse function source: {exc.msg}"
        raise ContractEvaluationError(msg) from exc
    return _find_function_node(tree, getattr(func, "__name__", ""))


def _parse_runtime_clause(  # noqa: PLR0913 - clause parsing context
    statement: ast.stmt,
    kind: ClauseKind,
    *,
    ordinal: int,
    scope: dict[str, TypeInfo | None],
    pure_calls: dict[str, PureCall],
    return_type: TypeInfo | None,
) -> ContractClause:
    if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
        msg = f"invalid {kind}(...) clause"
        raise ContractEvaluationError(msg)
    call = statement.value
    if call.keywords or any(isinstance(arg, ast.Starred) for arg in call.args) or len(call.args) != 1:
        msg = f"{kind}(...) takes exactly one lambda argument"
        raise ContractEvaluationError(msg)
    argument = call.args[0]
    if not isinstance(argument, ast.Lambda):
        msg = f"{kind}(...) requires a lambda argument; string contracts are rejected"
        raise ContractEvaluationError(msg)
    if (
        argument.args.args
        or argument.args.posonlyargs
        or argument.args.kwonlyargs
        or argument.args.vararg
        or argument.args.kwarg
        or argument.args.defaults
        or argument.args.kw_defaults
    ):
        msg = f"{kind}(lambda: EXPR) must not declare lambda parameters"
        raise ContractEvaluationError(msg)
    context = SpecContext(
        scope=scope,
        classes={},
        pure_calls=pure_calls,
        return_type=return_type,
        allow_result=kind == "ensures",
        allow_old=kind == "ensures",
    )
    try:
        parsed = parse_spec_expression(argument.body, context=context)
    except ContractSyntaxError as exc:
        msg = f"{exc.code}: {exc}"
        raise ContractEvaluationError(msg) from exc
    return ContractClause(kind=kind, expression=parsed.canonical, ordinal=ordinal)


def _pure_call_registry(func: object) -> tuple[dict[str, PureCall], dict[str, Callable[..., Any]]]:
    globals_map = getattr(func, "__globals__", None)
    if not isinstance(globals_map, dict):
        return {}, {}
    specs: dict[str, PureCall] = {}
    callables: dict[str, Callable[..., Any]] = {}
    for name, value in globals_map.items():
        if not callable(value):
            continue
        target = get_pyprove_target(value)
        if target is None or not (target.pure or target.predicate):
            continue
        try:
            signature = inspect.signature(value)
        except (TypeError, ValueError):
            continue
        positional = [
            param
            for param in signature.parameters.values()
            if param.kind in {inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD}
        ]
        minimum = sum(1 for param in positional if param.default is inspect.Parameter.empty)
        maximum = (
            None
            if any(param.kind is inspect.Parameter.VAR_POSITIONAL for param in signature.parameters.values())
            else len(positional)
        )
        specs[name] = PureCall(name=name, min_args=minimum, max_args=maximum, returns_bool=target.predicate)
        callables[name] = value
    return specs, callables


def extract_contract_bundle(func: object) -> ContractBundle:  # noqa: C901, PLR0912, PLR0915 - source extraction
    """Extract v2 clauses from a callable's source AST."""
    if not callable(func):
        msg = "get_contracts expects a callable"
        raise ContractEvaluationError(msg)
    node = _function_source_node(func)
    decorated = False
    for decorator in node.decorator_list:
        name = _decorator_name(decorator)
        if name in {"requires", "ensures"}:
            msg = "v0.1 string contract decorators are not supported in v2; use @pyprove and body lambdas"
            raise ContractEvaluationError(msg)
        if name == "pyprove":
            decorated = True
    clause_nodes = [
        child for child in ast.walk(node) if isinstance(child, ast.Expr) and _clause_expr_kind(child) is not None
    ]
    first_arg = node.args.args[0] if node.args.args else None
    is_method = first_arg is not None and first_arg.arg in {"self", "cls"} and first_arg.annotation is None
    if is_method and clause_nodes:
        raise ContractEvaluationError(_METHOD_CHECK_ERROR)
    if not decorated:
        if clause_nodes:
            msg = "contract clause needs an explicit @pyprove target decorator"
            raise ContractEvaluationError(msg)
        return ContractBundle(())
    scope: dict[str, TypeInfo | None] = {}
    for arg in node.args.args:
        type_info: TypeInfo | None = None
        if arg.annotation is not None:
            try:
                type_info = parse_type_node(arg.annotation, classes={})
            except ContractSyntaxError:
                type_info = None
        scope[arg.arg] = type_info
    return_type: TypeInfo | None = None
    if node.returns is not None:
        try:
            return_type = parse_type_node(node.returns, classes={})
        except ContractSyntaxError:
            return_type = None
    specs, _callables = _pure_call_registry(func)
    clauses: list[ContractClause] = []
    ordinals: dict[str, int] = {"requires": 0, "ensures": 0, "invariant": 0, "variant": 0}
    body = node.body
    index = 0
    if (
        body
        and isinstance(body[0], ast.Expr)
        and isinstance(body[0].value, ast.Constant)
        and isinstance(body[0].value.value, str)
    ):
        index = 1
    while index < len(body):
        kind = _clause_expr_kind(body[index])
        if kind not in {"requires", "ensures"}:
            break
        if is_method and clause_nodes:
            raise ContractEvaluationError(_METHOD_CHECK_ERROR)
        clause = _parse_runtime_clause(
            body[index],
            kind,
            ordinal=ordinals[kind],
            scope=scope,
            pure_calls=specs,
            return_type=return_type,
        )
        ordinals[kind] += 1
        clauses.append(clause)
        index += 1
    remaining = body[index:]
    for statement in remaining:
        for child in ast.walk(statement):
            if not isinstance(child, ast.Expr):
                continue
            kind = _clause_expr_kind(child)
            if kind is None:
                continue
            if kind in {"requires", "ensures"}:
                msg = f"{kind}(...) is not at the function prologue"
                raise ContractEvaluationError(msg)
            argument = child.value.args[0] if isinstance(child.value, ast.Call) and child.value.args else None
            expression = ast.unparse(argument.body) if isinstance(argument, ast.Lambda) else ""
            clauses.append(ContractClause(kind=kind, expression=expression, ordinal=ordinals[kind]))
            ordinals[kind] += 1
    if is_method and clauses:
        raise ContractEvaluationError(_METHOD_CHECK_ERROR)
    return ContractBundle(tuple(clauses))


def check_contracts[F: Callable[..., Any]](func: F, *args: Any, **kwargs: Any) -> Any:  # noqa: C901 - check stages
    """Evaluate v2 source clauses for one call and return the result."""
    bundle = extract_contract_bundle(func)
    if not bundle.clauses:
        return func(*args, **kwargs)
    if any(clause.kind not in {"requires", "ensures"} for clause in bundle.clauses):
        raise ContractEvaluationError(_LOOP_ERROR)
    signature = inspect.signature(func)
    bound = signature.bind(*args, **kwargs)
    bound.apply_defaults()
    params = tuple(signature.parameters)
    values = {name: bound.arguments[name] for name in params if name in bound.arguments}
    old_values = dict(values)
    specs, callables = _pure_call_registry(func)
    del specs
    name = getattr(func, "__name__", repr(func))
    pre_context = _EvalContext(env=dict(values), old_env=None, pure_calls=callables)
    for clause in bundle.clauses:
        if clause.kind != "requires":
            continue
        try:
            passed = bool(_evaluate_node(ast.parse(clause.expression, mode="eval"), pre_context))
        except (TypeError, ValueError, ZeroDivisionError, OverflowError, IndexError, KeyError) as exc:
            msg = f"cannot evaluate requires({clause.expression}): {exc}"
            raise ContractEvaluationError(msg) from exc
        if not passed:
            msg = f"requires({clause.expression}) violated for {name}"
            raise ContractViolation(msg)
    result = func(*args, **kwargs)
    post_context = _EvalContext(
        env={**values, "result": result},
        old_env=old_values,
        result_value=result,
        result_available=True,
        pure_calls=callables,
    )
    for clause in bundle.clauses:
        if clause.kind != "ensures":
            continue
        try:
            passed = bool(_evaluate_node(ast.parse(clause.expression, mode="eval"), post_context))
        except (TypeError, ValueError, ZeroDivisionError, OverflowError, IndexError, KeyError) as exc:
            msg = f"cannot evaluate ensures({clause.expression}): {exc}"
            raise ContractEvaluationError(msg) from exc
        if not passed:
            msg = f"ensures({clause.expression}) violated for {name}"
            raise ContractViolation(msg)
    return result
