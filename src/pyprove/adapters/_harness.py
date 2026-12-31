"""AST harness generation for pyprove adapters (no pyprove runtime import needed)."""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_ALLOWED_CALLS = frozenset({"abs", "min", "max"})


class HarnessError(Exception):
    """Raised when a contract or function cannot be translated."""


class _ReturnRewriter(ast.NodeTransformer):
    def __init__(self, ensures_nodes: list[ast.expr]) -> None:
        self.ensures_nodes = ensures_nodes

    def visit_Return(self, node: ast.Return) -> list[ast.stmt]:
        value = node.value if node.value is not None else ast.Constant(value=None)
        statements: list[ast.stmt] = [
            ast.Assign(targets=[ast.Name(id="_pyprove_result", ctx=ast.Store())], value=value)
        ]
        for ensure_node in self.ensures_nodes:
            statements.append(ast.Assert(test=copy.deepcopy(ensure_node), msg=None))
        statements.append(ast.Return(value=ast.Name(id="_pyprove_result", ctx=ast.Load())))
        return statements


@dataclass(frozen=True, slots=True)
class StructuralInfo:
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
        raise HarnessError(f"invalid contract expression: {exc.msg}") from exc


def _find_function(tree: ast.Module, name: str) -> ast.FunctionDef:
    matches = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
    if not matches:
        raise HarnessError(f"function {name!r} was not found in the source module")
    if len(matches) > 1:
        raise HarnessError(f"function {name!r} is ambiguous in the source module")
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
        def visit_Name(self, node: ast.Name) -> ast.AST:
            if node.id == "result":
                if old_style == "call":
                    return ast.Call(func=ast.Name(id=result_name, ctx=ast.Load()), args=[], keywords=[])
                return ast.Name(id=result_name, ctx=node.ctx)
            return node

        def visit_Call(self, node: ast.Call) -> ast.AST:
            if isinstance(node.func, ast.Name) and node.func.id == "old" and len(node.args) == 1:
                arg = node.args[0]
                if not isinstance(arg, ast.Name) or arg.id not in params:
                    raise HarnessError("old(...) takes one parameter name")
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
        elif isinstance(child, ast.ExceptHandler) and child.name:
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


def _nagini_unsafe_arithmetic(
    sources: list[ast.AST],
    guarded_params: frozenset[str],
    rebound_names: frozenset[str],
) -> bool:
    for source in sources:
        for child in ast.walk(source):
            if isinstance(child, ast.BinOp):
                if isinstance(child.op, ast.Div):
                    return True
                if isinstance(child.op, (ast.FloorDiv, ast.Mod)) and not _is_safe_nagini_divisor(
                    child.right, guarded_params, rebound_names
                ):
                    return True
            elif isinstance(child, ast.AugAssign):
                if isinstance(child.op, ast.Div):
                    return True
                if isinstance(child.op, (ast.FloorDiv, ast.Mod)):
                    if not _is_safe_nagini_divisor(child.value, guarded_params, rebound_names):
                        return True
                    if _negative_int_literal(child.value) is not None and not isinstance(child.target, ast.Name):
                        return True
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
        if node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
            return False
        if node.func.id == "abs":
            return len(node.args) == 1 and _is_integer_expression(node.args[0], int_params)
        if node.func.id in {"min", "max"}:
            return len(node.args) >= 2 and all(_is_integer_expression(arg, int_params) for arg in node.args)
    return False


def _nagini_unsafe_min_max(sources: list[ast.AST], int_params: frozenset[str]) -> bool:
    for source in sources:
        for child in ast.walk(source):
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id in {"min", "max"}:
                if child.keywords or any(isinstance(arg, ast.Starred) for arg in child.args):
                    return True
                if len(child.args) < 2:
                    return True
                if not all(_is_integer_expression(arg, int_params) for arg in child.args):
                    return True
    return False


class _NaginiLowerer(ast.NodeTransformer):
    """Rewrite Nagini fragments into Python-equivalent supported forms."""

    def visit_Call(self, node: ast.Call) -> ast.AST:
        visited = self.generic_visit(node)
        if not isinstance(visited, ast.Call):
            return visited
        node = visited
        if (
            isinstance(node.func, ast.Name)
            and node.func.id in {"min", "max"}
            and len(node.args) > 2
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

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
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

    def visit_AugAssign(self, node: ast.AugAssign) -> ast.AST:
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
        raise HarnessError("Nagini lowering produced a non-expression")
    return ast.fix_missing_locations(lowered)


def _structural_info(node: ast.FunctionDef, requires: tuple[str, ...], ensures: tuple[str, ...]) -> StructuralInfo:
    annotations = [*(arg.annotation for arg in node.args.args), node.returns]
    has_float = any(
        isinstance(annotation, ast.Name) and annotation.id == "float"
        for annotation in annotations
        if annotation is not None
    )
    body_clone = copy.deepcopy(node)
    body_clone.decorator_list = []
    contract_exprs = _contract_expressions(requires, ensures)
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
    guarded_params = _positive_guarded_params(requires, int_params)
    rebound_names = _rebound_names(node) | _nested_argument_names(node)
    return StructuralInfo(
        name=node.name,
        requires=requires,
        ensures=ensures,
        has_old=_uses_old(ensures),
        has_float=has_float,
        has_imports=False,
        structurally_total=not loops and not recursive and not unknown_call,
        has_division=has_division,
        has_string=_uses_strings(node, sources),
        has_min_max=_uses_min_max(sources),
        has_true_division=_uses_true_division(sources),
        nagini_unsafe_arithmetic=_nagini_unsafe_arithmetic(sources, guarded_params, rebound_names),
        nagini_unsafe_min_max=_nagini_unsafe_min_max(sources, int_params),
    )


def _clean_module(
    tree: ast.Module,
    *,
    target_name: str,
    mode: str,
    requires: tuple[str, ...],
    ensures: tuple[str, ...],
) -> tuple[ast.Module, StructuralInfo]:
    target = _find_function(tree, target_name)
    info = _structural_info(target, requires, ensures)
    params = {arg.arg for arg in target.args.args}
    new_body: list[ast.stmt] = []
    has_imports = False
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            if node.module in {"pyprove", "__future__"}:
                continue
            has_imports = True
            new_body.append(copy.deepcopy(node))
            continue
        if isinstance(node, ast.Import):
            if any(alias.name == "pyprove" or alias.name.startswith("pyprove.") for alias in node.names):
                continue
            has_imports = True
            new_body.append(copy.deepcopy(node))
            continue
        if not isinstance(node, ast.FunctionDef):
            new_body.append(copy.deepcopy(node))
            continue
        clone = copy.deepcopy(node)
        clone.decorator_list = [
            decorator for decorator in clone.decorator_list if _contract_name(decorator) not in {"requires", "ensures"}
        ]
        if clone.name != target_name:
            new_body.append(clone)
            continue
        if mode == "crosshair":
            prefix: list[ast.stmt] = []
            for expression in requires:
                prefix.append(ast.Assert(test=_parse_expression(expression), msg=None))
            old_names = sorted(
                {
                    arg.id
                    for expression in ensures
                    for call in ast.walk(_parse_expression(expression))
                    if isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "old"
                    for arg in call.args
                    if isinstance(arg, ast.Name)
                }
            )
            for old_name in old_names:
                prefix.append(
                    ast.Assign(
                        targets=[ast.Name(id=f"_pyprove_old_{old_name}", ctx=ast.Store())],
                        value=ast.Name(id=old_name, ctx=ast.Load()),
                    )
                )
            ensures_nodes = [
                _replace_result_and_old(
                    _parse_expression(expression), result_name="_pyprove_result", old_style="snapshot", params=params
                )
                for expression in ensures
            ]

            rewriter = _ReturnRewriter(ensures_nodes)
            rewritten_body: list[ast.stmt] = []
            for statement in clone.body:
                rewritten = rewriter.visit(statement)
                if isinstance(rewritten, list):
                    rewritten_body.extend(rewritten)
                elif rewritten is not None:
                    rewritten_body.append(rewritten)
            clone.body = prefix + rewritten_body
        elif mode == "esbmc":
            prefix = []
            for expression in requires:
                prefix.append(
                    ast.Expr(
                        value=ast.Call(
                            func=ast.Name(id="__ESBMC_requires", ctx=ast.Load()),
                            args=[_parse_expression(expression)],
                            keywords=[],
                        )
                    )
                )
            for expression in ensures:
                transformed = _replace_result_and_old(
                    _parse_expression(expression), result_name="__ESBMC_return_value", old_style="plain", params=params
                )
                prefix.append(
                    ast.Expr(
                        value=ast.Call(
                            func=ast.Name(id="__ESBMC_ensures", ctx=ast.Load()), args=[transformed], keywords=[]
                        )
                    )
                )
            clone.body = prefix + clone.body
        elif mode == "touchstone":
            decorators: list[ast.expr] = [
                ast.Call(
                    func=ast.Name(id="require", ctx=ast.Load()), args=[ast.Constant(value=expression)], keywords=[]
                )
                for expression in requires
            ]
            decorators += [
                ast.Call(func=ast.Name(id="ensure", ctx=ast.Load()), args=[ast.Constant(value=expression)], keywords=[])
                for expression in ensures
            ]
            clone.decorator_list = decorators
        elif mode == "nagini":
            lowered_clone = _NaginiLowerer().visit(clone)
            if not isinstance(lowered_clone, ast.FunctionDef):
                raise HarnessError("Nagini lowering produced an invalid function")
            clone = lowered_clone
            prefix = []
            for expression in requires:
                prefix.append(
                    ast.Expr(
                        value=ast.Call(
                            func=ast.Name(id="Requires", ctx=ast.Load()),
                            args=[_lower_nagini_expression(_parse_expression(expression))],
                            keywords=[],
                        )
                    )
                )
            for expression in ensures:
                transformed = _replace_result_and_old(
                    _parse_expression(expression), result_name="Result", old_style="call", params=params
                )
                transformed = _lower_nagini_expression(transformed)
                prefix.append(
                    ast.Expr(
                        value=ast.Call(func=ast.Name(id="Ensures", ctx=ast.Load()), args=[transformed], keywords=[])
                    )
                )
            clone.body = prefix + clone.body
        elif mode == "plain":
            pass
        else:
            raise HarnessError(f"unknown harness mode {mode!r}")
        if mode == "nagini":
            # Result/Old imports are added by the caller; keep imports clean here.
            pass
        new_body.append(clone)
    module = ast.Module(body=new_body, type_ignores=[])
    ast.fix_missing_locations(module)
    return module, StructuralInfo(
        name=info.name,
        requires=requires,
        ensures=ensures,
        has_old=info.has_old,
        has_float=info.has_float,
        has_imports=has_imports,
        structurally_total=info.structurally_total,
        has_division=info.has_division,
        has_string=info.has_string,
        has_min_max=info.has_min_max,
        has_true_division=info.has_true_division,
        nagini_unsafe_arithmetic=info.nagini_unsafe_arithmetic,
        nagini_unsafe_min_max=info.nagini_unsafe_min_max,
    )


def _source_from_obligation(obligation: dict[str, Any], project_root: Path) -> tuple[str, ast.Module]:
    source = obligation.get("source", {})
    file_name = str(source.get("file", ""))
    path = project_root / file_name
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise HarnessError(f"cannot read source {path}: {exc}") from exc
    try:
        tree = ast.parse(text, filename=str(path))
    except SyntaxError as exc:
        raise HarnessError(f"cannot parse source {path}: {exc}") from exc
    return text, tree


def build_harness(
    obligation: dict[str, Any],
    project_root: Path,
    *,
    mode: str,
) -> tuple[str, StructuralInfo]:
    _text, tree = _source_from_obligation(obligation, project_root)
    item_path = str(obligation.get("item_path", ""))
    target_name = item_path.rsplit(".", 1)[-1]
    requires, ensures = _contract_kinds(obligation)
    module, info = _clean_module(tree, target_name=target_name, mode=mode, requires=requires, ensures=ensures)
    if mode == "nagini":
        module.body.insert(
            0,
            ast.ImportFrom(
                module="nagini_contracts.contracts",
                names=[ast.alias(name=name) for name in ("Requires", "Ensures", "Result", "Old")],
                level=0,
            ),
        )
        ast.fix_missing_locations(module)
    return ast.unparse(module) + "\n", info
