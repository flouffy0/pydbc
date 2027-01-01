"""Generate standalone predicate modules for extracted v2 contracts."""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

if TYPE_CHECKING:
    from pyprove.manifest import Manifest
    from pyprove.models import ContractRecord, FunctionRecord

_HELPER_NAMES = frozenset({"old", "typed", "forall", "exists", "implies", "iff", "let"})
_SAFE_BUILTINS = frozenset({"abs", "min", "max", "len", "True", "False", "None"})
_TYPE_NAMES = frozenset({"int", "float", "bool", "str", "None", "list", "tuple", "dict", "set", "Optional"})
_PREDICATE_KINDS = frozenset({"requires", "ensures", "class_invariant"})
_BUILTIN_TYPE_NAMES = frozenset(
    {"int", "float", "bool", "str", "None", "list", "tuple", "dict", "set", "Optional", "Union"}
)


@dataclass(frozen=True, slots=True)
class GeneratedPredicate:
    """Generated predicate source file name and content."""

    filename: str
    source: str


def _safe_name(item_path: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", item_path)


def _signature(function: FunctionRecord, *, ensures: bool) -> str:
    pieces = [f"{param.name}: {param.ty}" for param in function.params]
    if ensures:
        pieces.append(f"_pyprove_result: {function.return_type or 'object'}")
    return ", ".join(pieces)


class _ResultRewriter(ast.NodeTransformer):
    @override
    def visit_Call(self, node: ast.Call) -> ast.AST:
        if isinstance(node.func, ast.Name) and node.func.id == "result":
            return ast.Name(id="_pyprove_result", ctx=ast.Load())
        return self.generic_visit(node)


def _rewrite_expression(canonical: str) -> ast.expr | None:
    try:
        tree = ast.parse(canonical, mode="eval")
    except SyntaxError:
        return None
    for child in ast.walk(tree):
        if (
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Name)
            and child.func.id not in _HELPER_NAMES
            and child.func.id not in _SAFE_BUILTINS
        ):
            return None
    rewriter = _ResultRewriter()
    rewritten = rewriter.visit(tree)
    ast.fix_missing_locations(rewritten)
    if not isinstance(rewritten, ast.Expression):
        return None
    return rewritten.body


def _free_names(node: ast.expr) -> set[str]:
    bound: set[str] = set()
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.Lambda):
            bound.update(arg.arg for arg in child.args.args)
        elif isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load):
            names.add(child.id)
    return names - bound


def _helper_source() -> list[str]:
    return [
        "from collections.abc import Callable, Iterable",
        "",
        "",
        "def old[T](value: T) -> T:",
        "    return value",
        "",
        "",
        "def typed[T](value: T, _type: object) -> T:",
        "    return value",
        "",
        "",
        "def forall[T](_domain: Iterable[T] | type[T], _predicate: Callable[[T], object]) -> bool:",
        "    return True",
        "",
        "",
        "def exists[T](_domain: Iterable[T] | type[T], _predicate: Callable[[T], object]) -> bool:",
        "    return False",
        "",
        "",
        "def implies(left: bool, right: bool) -> bool:",
        "    return (not left) or right",
        "",
        "",
        "def iff(left: bool, right: bool) -> bool:",
        "    return left == right",
        "",
        "",
        "def let[T, R](value: T, _type: object, body: Callable[[T], R]) -> R:",
        "    return body(value)",
        "",
        "",
    ]


def _supported_function(function: FunctionRecord) -> bool:
    if function.class_name is not None:
        return False
    annotations = [param.ty for param in function.params]
    if function.return_type is not None:
        annotations.append(function.return_type)
    for annotation in annotations:
        names = set(re.findall(r"[A-Za-z_]\w*", annotation))
        if not names <= _BUILTIN_TYPE_NAMES:
            return False
    return True


def generate_predicate_module(function: FunctionRecord) -> GeneratedPredicate:
    """Generate type-checkable predicates for one contracted function."""
    safe = _safe_name(function.item_path)
    lines = ["from __future__ import annotations", ""]
    lines += _helper_source()
    param_names = {param.name for param in function.params}
    for contract in function.contracts:
        if contract.kind not in _PREDICATE_KINDS:
            continue
        rewritten = _rewrite_expression(contract.canonical)
        if rewritten is None:
            continue
        names = _free_names(rewritten)
        ensures = contract.kind == "ensures"
        allowed = param_names | _SAFE_BUILTINS | _HELPER_NAMES | _TYPE_NAMES
        if ensures:
            allowed = allowed | {"_pyprove_result"}
        elif "_pyprove_result" in names:
            continue
        if not names <= allowed:
            continue
        name = f"_pyprove_{safe}_{contract.kind}_{contract.ordinal}"
        lines.append(f"def {name}({_signature(function, ensures=ensures)}) -> bool:")
        lines.append(f"    return {ast.unparse(rewritten)}")
        lines.append("")
    return GeneratedPredicate(filename=f"{safe}.py", source="\n".join(lines).rstrip() + "\n")


def generate_for_manifest(manifest: Manifest) -> tuple[GeneratedPredicate, ...]:
    """Generate predicate modules for all supported contracted functions."""
    return tuple(
        generate_predicate_module(function)
        for function in manifest.functions
        if function.supported and function.has_contracts and _supported_function(function)
    )


def contract_predicate_name(function: FunctionRecord, contract: ContractRecord) -> str:
    """Return the generated predicate name for a contract clause."""
    return f"_pyprove_{_safe_name(function.item_path)}_{contract.kind}_{contract.ordinal}"
