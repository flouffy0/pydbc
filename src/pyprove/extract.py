"""AST-only contract and manifest extraction without executing user code."""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass
from pathlib import Path

from pyprove.diagnostics import Diagnostic
from pyprove.digest import digest_file, digest_obj, digest_text
from pyprove.grammar import ContractSyntaxError, parse_expression
from pyprove.models import ContractRecord, FunctionRecord, Param

_SKIP_DIRS = frozenset({".venv", ".git", "__pycache__", ".pyprove", "build", "dist", ".pytest_cache", ".ruff_cache"})
_SIMPLE_TYPES = frozenset({"int", "float", "bool", "str", "None"})
_DYNAMIC_CALLS = frozenset({"eval", "exec", "__import__", "getattr", "setattr", "delattr", "globals", "locals", "vars"})
_UNSUPPORTED_NODES: tuple[type[ast.AST], ...] = (
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Lambda,
    ast.ListComp,
    ast.DictComp,
    ast.SetComp,
    ast.GeneratorExp,
    ast.Yield,
    ast.YieldFrom,
    ast.Await,
    ast.With,
    ast.AsyncWith,
    ast.Try,
    ast.Raise,
    ast.Assert,
    ast.Global,
    ast.Nonlocal,
    ast.Import,
    ast.ImportFrom,
)
_UNSUPPORTED_ATTRS: tuple[type[ast.AST], ...] = (ast.Attribute, ast.Subscript)


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    """Functions, diagnostics and closure digests extracted from a project."""

    root: Path
    functions: tuple[FunctionRecord, ...]
    diagnostics: tuple[Diagnostic, ...]
    files: tuple[str, ...]
    closure_digest: str
    declarations_digest: str
    static_closed: bool

    @property
    def has_errors(self) -> bool:
        """Return whether extraction produced any error-severity diagnostic."""
        return any(diagnostic.severity == "error" for diagnostic in self.diagnostics)


def module_name_for(relative: Path) -> str:
    """Derive the dotted module name from a project-relative path."""
    parts = list(relative.with_suffix("").parts)
    if parts and parts[0] == "src":
        parts = parts[1:]
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


def discover_python_files(root: Path, paths: tuple[str, ...] = (".",)) -> list[tuple[str, Path]]:
    """Discover project-relative Python files under the configured paths."""
    root = root.resolve()
    selected: dict[str, Path] = {}
    for raw in paths:
        base = (root / raw).resolve()
        if base.is_file() and base.suffix == ".py":
            candidates = [base]
        elif base.is_dir():
            candidates = sorted(base.rglob("*.py"))
        else:
            continue
        for path in candidates:
            if any(part in _SKIP_DIRS for part in path.parts):
                continue
            try:
                rel = path.relative_to(root).as_posix()
            except ValueError:
                continue
            selected[rel] = path
    return sorted(selected.items())


def _decorator_name(node: ast.expr) -> tuple[str | None, bool]:
    """Return (name, is_contract_name) for pyprove decorator recognition."""
    target = node.func if isinstance(node, ast.Call) else node
    if isinstance(target, ast.Name):
        return target.id, target.id in {"requires", "ensures"}
    if isinstance(target, ast.Attribute):
        return target.attr, target.attr in {"requires", "ensures"}
    return None, False


def _call_string(node: ast.expr) -> tuple[str | None, str | None]:
    if not isinstance(node, ast.Call):
        return None, "contract decorator must be called with a string literal"
    if node.keywords:
        return None, "contract decorator takes no keyword arguments"
    if len(node.args) != 1:
        return None, "contract decorator takes exactly one string argument"
    arg = node.args[0]
    if not isinstance(arg, ast.Constant) or not isinstance(arg.value, str):
        return None, "contract decorator argument must be a string literal"
    return arg.value, None


def _annotation_text(node: ast.expr | None) -> str | None:
    if node is None:
        return None
    return ast.unparse(node)


def _signature_problem(
    node: ast.FunctionDef,
    params: list[Param],
    return_type: str | None,
) -> str | None:
    args = node.args
    checks = (
        (return_type is None, "missing return annotation"),
        (
            return_type is not None and return_type not in _SIMPLE_TYPES,
            f"return annotation '{return_type}' is outside the v0 scalar subset",
        ),
        (
            bool(args.vararg or args.kwarg or args.kwonlyargs or args.posonlyargs),
            "only plain positional parameters are supported in v0",
        ),
        (bool(args.defaults), "default parameter values are outside the v0 scalar subset"),
        (any(param.name in {"result", "old"} for param in params), "parameter name 'result' or 'old' is reserved"),
    )
    for failed, message in checks:
        if failed:
            return message
    for param in params:
        if param.ty not in _SIMPLE_TYPES:
            return f"parameter type '{param.ty}' is outside the v0 scalar subset"
    return None


def _body_problem(node: ast.FunctionDef) -> str | None:
    body_clone = copy.deepcopy(node)
    body_clone.decorator_list = []
    for child in ast.walk(body_clone):
        if isinstance(child, (*_UNSUPPORTED_NODES, *_UNSUPPORTED_ATTRS)):
            return f"unsupported construct {type(child).__name__} in v0"
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id in _DYNAMIC_CALLS:
            return f"dynamic call '{child.func.id}' is unsupported in v0"
    return None


def _function_unsupported(node: ast.FunctionDef, params: list[Param], return_type: str | None) -> str | None:
    signature_problem = _signature_problem(node, params, return_type)
    if signature_problem is not None:
        return signature_problem
    return _body_problem(node)


def _implementation_digest(node: ast.FunctionDef) -> str:
    clone = copy.deepcopy(node)
    kept: list[ast.expr] = []
    for decorator in clone.decorator_list:
        _name, is_contract = _decorator_name(decorator)
        if is_contract:
            continue
        kept.append(decorator)
    clone.decorator_list = kept
    return digest_obj(ast.dump(clone, include_attributes=False))


def _declaration_digest(tree: ast.Module) -> str:
    declarations = [
        ast.dump(node, include_attributes=False)
        for node in tree.body
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    return digest_obj(declarations)


def _module_static_closed(tree: ast.Module) -> bool:
    for child in ast.walk(tree):
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id in _DYNAMIC_CALLS:
            return False
        if isinstance(child, ast.Import) and any(alias.name in {"importlib", "runpy"} for alias in child.names):
            return False
        if isinstance(child, ast.ImportFrom) and child.module in {"importlib", "runpy"}:
            return False
    return True


def _split_decorators(node: ast.FunctionDef) -> tuple[list[tuple[str, ast.expr]], list[ast.expr]]:
    contract_decorators: list[tuple[str, ast.expr]] = []
    other_decorators: list[ast.expr] = []
    for decorator in node.decorator_list:
        name, is_contract = _decorator_name(decorator)
        if is_contract and name is not None:
            contract_decorators.append((name, decorator))
        else:
            other_decorators.append(decorator)
    return contract_decorators, other_decorators


def _collect_params(
    node: ast.FunctionDef,
    rel: str,
    module: str,
    diagnostics: list[Diagnostic],
) -> tuple[list[Param], list[str], bool]:
    params: list[Param] = []
    param_names: list[str] = []
    malformed = False
    for arg in node.args.args:
        ty = _annotation_text(arg.annotation)
        if ty is None:
            diagnostics.append(
                Diagnostic(
                    code="PYPROVE-EXTRACT-004",
                    message=f"parameter '{arg.arg}' needs a type annotation",
                    path=rel,
                    line=node.lineno,
                    column=node.col_offset + 1,
                    function_id=f"{module}.{node.name}",
                )
            )
            malformed = True
            ty = "Unknown"
        params.append(Param(arg.arg, ty))
        param_names.append(arg.arg)
    return params, param_names, malformed


def _decorator_location(node: ast.FunctionDef, decorator: ast.expr) -> tuple[int, int]:
    line = int(getattr(decorator, "lineno", node.lineno))
    column = int(getattr(decorator, "col_offset", node.col_offset)) + 1
    return line, column


def _collect_contracts(  # noqa: PLR0913, PLR0917 - extraction helper carries source context explicitly
    node: ast.FunctionDef,
    rel: str,
    module: str,
    param_names: list[str],
    contract_decorators: list[tuple[str, ast.expr]],
    diagnostics: list[Diagnostic],
) -> tuple[list[ContractRecord], bool]:
    contracts: list[ContractRecord] = []
    ordinals = {"requires": 0, "ensures": 0}
    malformed = False
    for kind, decorator in contract_decorators:
        expression, error = _call_string(decorator)
        line, column = _decorator_location(node, decorator)
        if error is not None or expression is None:
            diagnostics.append(
                Diagnostic(
                    code="PYPROVE-EXTRACT-002",
                    message=error or "invalid contract decorator",
                    path=rel,
                    line=line,
                    column=column,
                    function_id=f"{module}.{node.name}",
                )
            )
            malformed = True
            continue
        try:
            parsed = parse_expression(
                expression,
                params=param_names,
                allow_result=kind == "ensures",
                allow_old=kind == "ensures",
            )
        except ContractSyntaxError as exc:
            diagnostics.append(
                Diagnostic(
                    code=exc.code,
                    message=str(exc),
                    path=rel,
                    line=line,
                    column=column,
                    function_id=f"{module}.{node.name}",
                )
            )
            malformed = True
            continue
        ordinal = ordinals[kind]
        ordinals[kind] = ordinal + 1
        contracts.append(
            ContractRecord(
                kind=kind,
                ordinal=ordinal,
                expression=expression,
                canonical=parsed.canonical,
                digest=digest_obj({"kind": kind, "canonical": parsed.canonical}),
                file=rel,
                line=line,
                column=column,
            )
        )
    return contracts, malformed


def _extract_function(
    node: ast.FunctionDef,
    rel: str,
    module: str,
    diagnostics: list[Diagnostic],
) -> FunctionRecord:
    contract_decorators, other_decorators = _split_decorators(node)
    params, param_names, malformed_params = _collect_params(node, rel, module, diagnostics)
    contracts, malformed_contracts = _collect_contracts(
        node,
        rel,
        module,
        param_names,
        contract_decorators,
        diagnostics,
    )
    return_type = _annotation_text(node.returns)
    unsupported_reason = _function_unsupported(node, params, return_type)
    if other_decorators:
        unsupported_reason = "non-pyprove decorators are unsupported in v0"
    if malformed_params or malformed_contracts:
        unsupported_reason = "contract extraction failed"
    return FunctionRecord(
        module=module,
        name=node.name,
        qualname=node.name,
        path=rel,
        line=node.lineno,
        column=node.col_offset + 1,
        params=tuple(params),
        return_type=return_type,
        contracts=tuple(contracts),
        implementation_digest=_implementation_digest(node),
        supported=unsupported_reason is None,
        unsupported_reason=unsupported_reason,
    )


def _extract_module_functions(
    rel: str,
    module: str,
    tree: ast.Module,
    diagnostics: list[Diagnostic],
) -> list[FunctionRecord]:
    functions: list[FunctionRecord] = []
    for node in tree.body:
        if isinstance(node, ast.AsyncFunctionDef):
            if any(_decorator_name(decorator)[1] for decorator in node.decorator_list):
                diagnostics.append(
                    Diagnostic(
                        code="PYPROVE-EXTRACT-003",
                        message="async functions are unsupported in v0",
                        path=rel,
                        line=node.lineno,
                        column=node.col_offset + 1,
                        function_id=f"{module}.{node.name}",
                    )
                )
            continue
        if isinstance(node, ast.FunctionDef):
            functions.append(_extract_function(node, rel, module, diagnostics))
    return functions


def extract_project(
    root: str | Path,
    *,
    paths: tuple[str, ...] = (".",),
    extra_closure_files: tuple[str, ...] = ("pyproject.toml", "uv.lock"),
) -> ExtractionResult:
    """Extract contracts and implementation digests for one project root."""
    root_path = Path(root).resolve()
    files = discover_python_files(root_path, paths)
    diagnostics: list[Diagnostic] = []
    functions: list[FunctionRecord] = []
    declarations: list[str] = []
    closure_entries: list[dict[str, str]] = []
    static_closed = True

    for rel, path in files:
        closure_entries.append({"path": rel, "digest": digest_file(path)})
        try:
            tree = ast.parse(path.read_bytes().decode("utf-8"), filename=rel)
        except (UnicodeDecodeError, SyntaxError) as exc:
            diagnostics.append(Diagnostic(code="PYPROVE-EXTRACT-001", message=f"cannot parse {rel}: {exc}", path=rel))
            static_closed = False
            continue
        module = module_name_for(Path(rel))
        declarations.append(_declaration_digest(tree))
        if not _module_static_closed(tree):
            static_closed = False
        diagnostics.extend([])
        module_functions = _extract_module_functions(rel, module, tree, diagnostics)
        functions.extend(module_functions)

    for extra in extra_closure_files:
        extra_path = root_path / extra
        if extra_path.is_file():
            closure_entries.append({"path": extra, "digest": digest_file(extra_path)})
    closure_digest = digest_obj(sorted(closure_entries, key=lambda item: item["path"]))
    declarations_digest = digest_obj(sorted(declarations))
    functions.sort(key=lambda record: record.item_path)
    diagnostics.sort(key=lambda diagnostic: diagnostic.sort_key())
    return ExtractionResult(
        root=root_path,
        functions=tuple(functions),
        diagnostics=tuple(diagnostics),
        files=tuple(rel for rel, _ in files),
        closure_digest=closure_digest,
        declarations_digest=declarations_digest,
        static_closed=static_closed,
    )


def function_source_digest(source: str) -> str:
    """Return a stable digest for function source text."""
    return digest_text(source)
