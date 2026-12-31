"""AST harness generation for pydbc adapters (no pydbc runtime import needed)."""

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
        statements: list[ast.stmt] = [ast.Assign(targets=[ast.Name(id="_pydbc_result", ctx=ast.Store())], value=value)]
        for ensure_node in self.ensures_nodes:
            statements.append(ast.Assert(test=copy.deepcopy(ensure_node), msg=None))
        statements.append(ast.Return(value=ast.Name(id="_pydbc_result", ctx=ast.Load())))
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
                    return ast.Name(id=f"_pydbc_old_{arg.id}", ctx=ast.Load())
                return ast.Name(id=arg.id, ctx=arg.ctx)
            return self.generic_visit(node)

    rewritten = Rewriter().visit(copy.deepcopy(node))
    return ast.fix_missing_locations(rewritten)


def _uses_strings(node: ast.FunctionDef, requires: tuple[str, ...], ensures: tuple[str, ...]) -> bool:
    annotations = [*(arg.annotation for arg in node.args.args), node.returns]
    if any(
        isinstance(annotation, ast.Name) and annotation.id == "str"
        for annotation in annotations
        if annotation is not None
    ):
        return True
    sources: list[ast.AST] = list(node.body)
    for expression in (*requires, *ensures):
        try:
            sources.append(_parse_expression(expression))
        except HarnessError:
            continue
    for source in sources:
        for child in ast.walk(source):
            if isinstance(child, ast.Constant) and isinstance(child.value, str):
                return True
    return False


def _uses_min_max(node: ast.FunctionDef, requires: tuple[str, ...], ensures: tuple[str, ...]) -> bool:
    sources: list[ast.AST] = list(node.body)
    for expression in (*requires, *ensures):
        try:
            sources.append(_parse_expression(expression))
        except HarnessError:
            continue
    for source in sources:
        for child in ast.walk(source):
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id in {"min", "max"}:
                return True
    return False


def _structural_info(node: ast.FunctionDef, requires: tuple[str, ...], ensures: tuple[str, ...]) -> StructuralInfo:
    has_float = any(
        isinstance(annotation, ast.Name) and annotation.id == "float"
        for annotation in [*(arg.annotation for arg in node.args.args), node.returns]
        if annotation is not None
    )
    body_clone = copy.deepcopy(node)
    body_clone.decorator_list = []
    for child in ast.walk(body_clone):
        if isinstance(child, ast.Constant) and isinstance(child.value, float):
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
    has_division = any(isinstance(child, (ast.Div, ast.FloorDiv, ast.Mod)) for child in ast.walk(body_clone))
    return StructuralInfo(
        name=node.name,
        requires=requires,
        ensures=ensures,
        has_old=_uses_old(ensures),
        has_float=has_float,
        has_imports=False,
        structurally_total=not loops and not recursive and not unknown_call,
        has_division=has_division,
        has_string=_uses_strings(node, requires, ensures),
        has_min_max=_uses_min_max(node, requires, ensures),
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
            if node.module in {"pydbc", "__future__"}:
                continue
            has_imports = True
            new_body.append(copy.deepcopy(node))
            continue
        if isinstance(node, ast.Import):
            if any(alias.name == "pydbc" or alias.name.startswith("pydbc.") for alias in node.names):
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
                        targets=[ast.Name(id=f"_pydbc_old_{old_name}", ctx=ast.Store())],
                        value=ast.Name(id=old_name, ctx=ast.Load()),
                    )
                )
            ensures_nodes = [
                _replace_result_and_old(
                    _parse_expression(expression), result_name="_pydbc_result", old_style="snapshot", params=params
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
            if info.has_old:
                raise HarnessError("old(...) is not supported by the Touchstone adapter")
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
            prefix = []
            for expression in requires:
                prefix.append(
                    ast.Expr(
                        value=ast.Call(
                            func=ast.Name(id="Requires", ctx=ast.Load()),
                            args=[_parse_expression(expression)],
                            keywords=[],
                        )
                    )
                )
            for expression in ensures:
                transformed = _replace_result_and_old(
                    _parse_expression(expression), result_name="Result", old_style="call", params=params
                )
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
