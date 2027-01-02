"""AST-only v2 contract and manifest extraction without executing user code."""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from pyprove.diagnostics import Diagnostic
from pyprove.digest import digest_file, digest_obj, digest_text
from pyprove.grammar import (
    CANONICAL_VERSION,
    ContractSyntaxError,
    ParsedExpression,
    PureCall,
    SpecContext,
    TypeInfo,
    parse_measure_expression,
    parse_spec_expression,
    parse_type_node,
    parse_type_text,
)
from pyprove.models import ClassRecord, ContractRecord, FieldRecord, FunctionRecord, Param, TargetConfig

if TYPE_CHECKING:
    from collections.abc import Sequence

_SKIP_DIRS = frozenset({".venv", ".git", "__pycache__", ".pyprove", "build", "dist", ".pytest_cache", ".ruff_cache"})
_DYNAMIC_CALLS = frozenset({"eval", "exec", "__import__", "getattr", "setattr", "delattr", "globals", "locals", "vars"})
_UNSUPPORTED_BODY_NODES: tuple[type[ast.AST], ...] = (
    ast.AsyncFor,
    ast.AsyncWith,
    ast.With,
    ast.Try,
    ast.TryStar,
    ast.Raise,
    ast.Assert,
    ast.Global,
    ast.Nonlocal,
    ast.Import,
    ast.ImportFrom,
    ast.Lambda,
    ast.ListComp,
    ast.DictComp,
    ast.SetComp,
    ast.GeneratorExp,
    ast.Yield,
    ast.YieldFrom,
    ast.Await,
    ast.Break,
    ast.Continue,
    ast.Match,
    ast.FunctionDef,
    ast.AsyncFunctionDef,
    ast.ClassDef,
)
_CLAUSE_NAMES = frozenset({"requires", "ensures", "invariant", "variant"})
_PROLOGUE_KINDS = frozenset({"requires", "ensures", "variant"})
_LOOP_KINDS = frozenset({"invariant", "variant"})
_PYPROVE_OPTION_NAMES = frozenset(
    {"backend", "backends", "timeout_ms", "preflight", "options", "pure", "predicate", "enabled"}
)
_ALLOWED_DECORATORS = frozenset({"pyprove", "requires", "ensures", "dataclass", "staticmethod", "classmethod"})
_CONTRACT_ORDERS = ("requires", "ensures", "invariant", "variant")
_ICONTRACT_REQUIRE = "icontract.require"


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    """Functions, classes, diagnostics and closure digests extracted from a project."""

    root: Path
    functions: tuple[FunctionRecord, ...]
    diagnostics: tuple[Diagnostic, ...]
    files: tuple[str, ...]
    closure_digest: str
    declarations_digest: str
    static_closed: bool
    classes: tuple[ClassRecord, ...] = ()

    @property
    def has_errors(self) -> bool:
        """Return whether extraction produced any error-severity diagnostic."""
        return any(diagnostic.severity == "error" for diagnostic in self.diagnostics)


@dataclass(frozen=True, slots=True)
class _Issue:
    code: str
    message: str
    line: int | None = None
    column: int | None = None


@dataclass(frozen=True, slots=True)
class _TargetParse:
    config: TargetConfig | None
    decorated: bool
    legacy: bool
    issues: tuple[_Issue, ...] = ()
    other_decorators: tuple[str, ...] = ()
    icontract_requires: tuple[ast.expr, ...] = ()


@dataclass(slots=True)
class _ModuleInfo:
    rel: str
    module: str
    tree: ast.Module
    source: str
    imports: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class _ClassScan:
    rel: str
    module: str
    qualname: str
    node: ast.ClassDef
    fields: dict[str, str]
    dataclass_flag: bool
    parse: _TargetParse
    bindings: dict[str, str] = field(default_factory=dict)


@dataclass(slots=True)
class _ContractState:
    contracts: list[ContractRecord] = field(default_factory=list)
    ordinals: dict[str, int] = field(default_factory=lambda: dict.fromkeys(_CONTRACT_ORDERS, 0))
    features: set[str] = field(default_factory=set)
    malformed: bool = False
    loop_counter: int = 0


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


def _decorator_target(node: ast.expr) -> ast.expr:
    return node.func if isinstance(node, ast.Call) else node


def _decorator_name(node: ast.expr) -> str | None:
    target = _decorator_target(node)
    if isinstance(target, ast.Name):
        return target.id
    if isinstance(target, ast.Attribute):
        return target.attr
    return None


def _decorator_dotted_name(node: ast.expr, *, bindings: dict[str, str]) -> str | None:
    target = _decorator_target(node)
    if isinstance(target, ast.Name):
        return bindings.get(target.id, target.id)
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
        head = bindings.get(target.value.id, target.value.id)
        return f"{head}.{target.attr}"
    return None


def _annotation_text(node: ast.expr | None) -> str | None:
    if node is None:
        return None
    return ast.unparse(node)


def _literal_option_value(node: ast.expr) -> tuple[object, str | None]:
    try:
        value = ast.literal_eval(node)
    except (ValueError, TypeError, SyntaxError):
        return None, "pyprove option value must be a Python literal"
    return value, None


def _valid_option_scalar(value: object) -> bool:
    return value is None or isinstance(value, (bool, int, float, str))


def _valid_option_value(value: object) -> bool:
    if _valid_option_scalar(value):
        return True
    if isinstance(value, list):
        return all(_valid_option_value(item) for item in value)
    if isinstance(value, dict):
        return all(isinstance(key, str) and bool(key) and _valid_option_value(item) for key, item in value.items())
    return False


def _validate_target_option(  # noqa: C901, PLR0911, PLR0912 - option schema dispatch
    name: str, value: object
) -> tuple[object | None, str | None]:
    if name == "backend":
        if not isinstance(value, str) or not value:
            return None, "pyprove backend must be a non-empty string"
        return value, None
    if name == "backends":
        if not isinstance(value, (list, tuple)) or not value:
            return None, "pyprove backends must be a non-empty ordered list or tuple"
        if any(not isinstance(item, str) or not item for item in value):
            return None, "pyprove backends entries must be non-empty strings"
        if len(set(value)) != len(value):
            return None, "pyprove backends must not contain duplicate backend names"
        return tuple(value), None
    if name == "timeout_ms":
        if not isinstance(value, int) or isinstance(value, bool):
            return None, "pyprove timeout_ms must be an integer"
        if value <= 0:
            return None, "pyprove timeout_ms must be positive"
        return value, None
    if name == "preflight":
        if not isinstance(value, bool):
            return None, "pyprove preflight must be a boolean"
        return value, None
    if name == "options":
        if not isinstance(value, dict) or not all(isinstance(key, str) and key for key in value):
            return None, "pyprove options must be a mapping with non-empty string keys"
        if not all(_valid_option_value(item) for item in value.values()):
            return None, "pyprove options contain an unsupported value"
        return dict(value), None
    if name in {"pure", "predicate", "enabled"}:
        if not isinstance(value, bool):
            return None, f"pyprove {name} must be a boolean"
        return value, None
    return None, f"unknown pyprove option {name!r}"


def _parse_pyprove_decorator(
    decorator: ast.expr,
) -> tuple[dict[str, object], list[_Issue]]:
    values: dict[str, object] = {"options": {}}
    issues: list[_Issue] = []
    if not isinstance(decorator, ast.Call):
        return values, issues
    line = getattr(decorator, "lineno", None)
    column = getattr(decorator, "col_offset", None)
    column = None if column is None else column + 1
    if decorator.args:
        issues.append(_Issue("PYPROVE-CONTRACT-OPTION", "pyprove decorator accepts keyword options only", line, column))
    seen_backend_keys: set[str] = set()
    for keyword in decorator.keywords:
        if keyword.arg is None:
            issues.append(_Issue("PYPROVE-CONTRACT-OPTION", "pyprove options cannot use ** expansion", line, column))
            continue
        if keyword.arg not in _PYPROVE_OPTION_NAMES:
            issues.append(
                _Issue(
                    "PYPROVE-CONTRACT-OPTION",
                    f"unknown pyprove option {keyword.arg!r}",
                    getattr(keyword.value, "lineno", line),
                    getattr(keyword.value, "col_offset", 0) + 1,
                )
            )
            continue
        if keyword.arg in {"backend", "backends"}:
            seen_backend_keys.add(keyword.arg)
        raw, error = _literal_option_value(keyword.value)
        if error is not None:
            issues.append(
                _Issue(
                    "PYPROVE-CONTRACT-OPTION",
                    error,
                    getattr(keyword.value, "lineno", line),
                    getattr(keyword.value, "col_offset", 0) + 1,
                )
            )
            continue
        validated, problem = _validate_target_option(keyword.arg, raw)
        if problem is not None:
            issues.append(
                _Issue(
                    "PYPROVE-CONTRACT-OPTION",
                    problem,
                    getattr(keyword.value, "lineno", line),
                    getattr(keyword.value, "col_offset", 0) + 1,
                )
            )
            continue
        values[keyword.arg] = validated
    if seen_backend_keys == {"backend", "backends"}:
        issues.append(
            _Issue("PYPROVE-CONTRACT-OPTION", "pyprove accepts either backend or backends, not both", line, column)
        )
    return values, issues


@dataclass(slots=True)
class _DecoratorScan:
    pyprove: list[ast.expr] = field(default_factory=list)
    icontract_requires: list[ast.expr] = field(default_factory=list)
    legacy: bool = False
    issues: list[_Issue] = field(default_factory=list)
    other: list[str] = field(default_factory=list)


def _is_icontract_require(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    decorator: ast.expr,
    *,
    bindings: dict[str, str],
) -> bool:
    if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return False
    return _decorator_dotted_name(decorator, bindings=bindings) == _ICONTRACT_REQUIRE


def _scan_decorators(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    *,
    bindings: dict[str, str],
) -> _DecoratorScan:
    scan = _DecoratorScan()
    for decorator in node.decorator_list:
        name = _decorator_name(decorator)
        if name in {"requires", "ensures"}:
            scan.legacy = True
            line = getattr(decorator, "lineno", None)
            column = getattr(decorator, "col_offset", None)
            scan.issues.append(
                _Issue(
                    "PYPROVE-MIGRATION-V1",
                    (
                        "v0.1 string contract decorators are not supported in v2; "
                        "use @pyprove with requires(lambda: ...) and ensures(lambda: ...) in the body"
                    ),
                    line,
                    None if column is None else column + 1,
                )
            )
        elif name == "pyprove":
            scan.pyprove.append(decorator)
        elif _is_icontract_require(node, decorator, bindings=bindings):
            scan.icontract_requires.append(decorator)
        elif name not in _ALLOWED_DECORATORS:
            scan.other.append(name or type(_decorator_target(decorator)).__name__)
    if scan.pyprove and scan.icontract_requires:
        # Mixed targets stay unsupported as non-pyprove decorators until the
        # frontend conflict diagnostic exists.
        scan.other.extend(_decorator_name(decorator) or _ICONTRACT_REQUIRE for decorator in scan.icontract_requires)
        scan.icontract_requires.clear()
    return scan


def _parse_target_decorators(
    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
    *,
    bindings: dict[str, str],
) -> _TargetParse:
    scan = _scan_decorators(node, bindings=bindings)
    pyprove_decorators = scan.pyprove
    icontract_requires = scan.icontract_requires
    legacy = scan.legacy
    issues = scan.issues
    other = scan.other
    if len(pyprove_decorators) > 1:
        first = pyprove_decorators[1]
        issues.append(
            _Issue(
                "PYPROVE-EXTRACT-DECORATOR",
                "only one @pyprove decorator is allowed per target",
                getattr(first, "lineno", getattr(node, "lineno", None)),
                getattr(first, "col_offset", 0) + 1,
            )
        )
    if not pyprove_decorators:
        if icontract_requires:
            return _TargetParse(
                config=TargetConfig(),
                decorated=True,
                legacy=legacy,
                issues=tuple(issues),
                other_decorators=tuple(other),
                icontract_requires=tuple(icontract_requires),
            )
        return _TargetParse(
            config=None, decorated=False, legacy=legacy, issues=tuple(issues), other_decorators=tuple(other)
        )
    values: dict[str, object] = {"options": {}}
    for decorator in pyprove_decorators[:1]:
        parsed, decorator_issues = _parse_pyprove_decorator(decorator)
        values.update(parsed)
        issues.extend(decorator_issues)
    raw_options = values.get("options", {})
    options = raw_options if isinstance(raw_options, dict) else {}
    raw_backend = values.get("backend")
    backend = raw_backend if isinstance(raw_backend, str) else None
    raw_backends = values.get("backends")
    backends = raw_backends if isinstance(raw_backends, tuple) else ()
    raw_timeout = values.get("timeout_ms")
    timeout_ms = raw_timeout if isinstance(raw_timeout, int) and not isinstance(raw_timeout, bool) else None
    raw_preflight = values.get("preflight")
    preflight = raw_preflight if isinstance(raw_preflight, bool) else None
    raw_pure = values.get("pure")
    raw_predicate = values.get("predicate")
    raw_enabled = values.get("enabled")
    config = TargetConfig(
        backend=backend,
        backends=backends,
        timeout_ms=timeout_ms,
        preflight=preflight,
        options=tuple(sorted(options.items())),
        pure=raw_pure if isinstance(raw_pure, bool) else False,
        predicate=raw_predicate if isinstance(raw_predicate, bool) else False,
        enabled=raw_enabled if isinstance(raw_enabled, bool) else True,
    )
    return _TargetParse(
        config=config, decorated=True, legacy=legacy, issues=tuple(issues), other_decorators=tuple(other)
    )


def _emit_issues(  # noqa: PLR0913 - extraction context parameters
    parse: _TargetParse,
    *,
    rel: str,
    module: str,
    qualname: str,
    diagnostics: list[Diagnostic],
    fallback_line: int,
    fallback_column: int,
) -> bool:
    had_errors = False
    for issue in parse.issues:
        diagnostics.append(
            Diagnostic(
                code=issue.code,
                message=issue.message,
                path=rel,
                line=issue.line if issue.line is not None else fallback_line,
                column=issue.column if issue.column is not None else fallback_column,
                function_id=f"{module}.{qualname}" if module else qualname,
            )
        )
        had_errors = True
    return had_errors


def _has_dataclass_decorator(node: ast.ClassDef) -> bool:
    return any(_decorator_name(decorator) == "dataclass" for decorator in node.decorator_list)


def _infer_value_type(node: ast.expr | None, param_types: dict[str, str]) -> str:  # noqa: C901, PLR0911 - literal inference
    if node is None:
        return "None"
    if isinstance(node, ast.Constant):
        if node.value is None:
            return "None"
        if isinstance(node.value, bool):
            return "bool"
        if isinstance(node.value, int):
            return "int"
        if isinstance(node.value, float):
            return "float"
        if isinstance(node.value, str):
            return "str"
        return "Unknown"
    if isinstance(node, ast.Name):
        return param_types.get(node.id, "Unknown")
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        return _infer_value_type(node.operand, param_types)
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"range", "len", "abs", "min", "max"}
    ):
        return "int"
    return "Unknown"


def _collect_method_self_fields(statement: ast.FunctionDef, fields: dict[str, str]) -> None:
    param_types = {arg.arg: ast.unparse(arg.annotation) for arg in statement.args.args if arg.annotation is not None}
    for child in ast.walk(statement):
        if isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Attribute):
            target = child.target
            if isinstance(target.value, ast.Name) and target.value.id == "self":
                fields[target.attr] = ast.unparse(child.annotation)
        elif isinstance(child, ast.Assign):
            for assign_target in child.targets:
                if (
                    isinstance(assign_target, ast.Attribute)
                    and isinstance(assign_target.value, ast.Name)
                    and assign_target.value.id == "self"
                    and assign_target.attr not in fields
                ):
                    fields[assign_target.attr] = _infer_value_type(child.value, param_types)
        elif (
            isinstance(child, ast.AugAssign)
            and isinstance(child.target, ast.Attribute)
            and isinstance(child.target.value, ast.Name)
            and child.target.value.id == "self"
            and child.target.attr not in fields
        ):
            fields[child.target.attr] = "Unknown"


def _collect_class_fields(node: ast.ClassDef) -> dict[str, str]:
    fields: dict[str, str] = {}
    for statement in node.body:
        if isinstance(statement, ast.AnnAssign) and isinstance(statement.target, ast.Name):
            fields[statement.target.id] = ast.unparse(statement.annotation)
        elif isinstance(statement, ast.FunctionDef):
            _collect_method_self_fields(statement, fields)
    return fields


def _module_imports(tree: ast.Module) -> dict[str, str]:
    imports: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.ImportFrom) and node.module is not None and node.level == 0:
            for alias in node.names:
                if alias.name == "*":
                    continue
                local = alias.asname or alias.name
                imports[local] = f"{node.module}.{alias.name}"
    return imports


def _module_bindings(tree: ast.Module) -> dict[str, str]:
    bindings: dict[str, str] = {}
    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.asname is not None:
                    bindings[alias.asname] = alias.name
                else:
                    head = alias.name.split(".", 1)[0]
                    bindings[head] = head
    bindings.update(_module_imports(tree))
    return bindings


def _build_class_map(scans: dict[str, list[_ClassScan]]) -> dict[str, dict[str, str]]:
    counts: dict[str, int] = {}
    for module_scans in scans.values():
        for scan in module_scans:
            counts[scan.node.name] = counts.get(scan.node.name, 0) + 1
    mapping: dict[str, dict[str, str]] = {}
    for module_scans in scans.values():
        for scan in module_scans:
            fields = dict(scan.fields)
            mapping[f"{scan.module}.{scan.qualname}"] = fields
            if counts[scan.node.name] == 1:
                mapping[scan.node.name] = fields
    return mapping


def _module_class_map(
    info: _ModuleInfo,
    local_scans: list[_ClassScan],
    global_map: dict[str, dict[str, str]],
) -> dict[str, dict[str, str]]:
    classes = dict(global_map)
    for scan in local_scans:
        classes[scan.node.name] = dict(scan.fields)
        classes[f"{scan.module}.{scan.qualname}"] = dict(scan.fields)
    for alias, qualified in info.imports.items():
        fields = global_map.get(qualified)
        if fields is not None:
            classes[alias] = fields
    return classes


_RESERVED_PARAM_NAMES = frozenset(
    {
        "result",
        "old",
        "forall",
        "exists",
        "implies",
        "iff",
        "let",
        "typed",
        "requires",
        "ensures",
        "invariant",
        "variant",
    }
)


@dataclass(slots=True)
class _Signature:
    params: list[Param] = field(default_factory=list)
    param_types: dict[str, TypeInfo | None] = field(default_factory=dict)
    return_type: TypeInfo | None = None
    return_text: str | None = None
    malformed: bool = False
    problem: str | None = None


def _call_name(node: ast.Call) -> str | None:
    if isinstance(node.func, ast.Name):
        return node.func.id
    if isinstance(node.func, ast.Attribute):
        return node.func.attr
    return None


def _clause_kind(node: ast.stmt) -> str | None:
    if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
        return None
    name = _call_name(node.value)
    return name if name in _CLAUSE_NAMES else None


def _strip_body(body: list[ast.stmt]) -> list[ast.stmt]:
    stripped: list[ast.stmt] = []
    for statement in body:
        if _clause_kind(statement) is not None:
            continue
        if isinstance(statement, (ast.While, ast.For, ast.If)):
            statement.body = _strip_body(statement.body)
            statement.orelse = _strip_body(statement.orelse)
        stripped.append(statement)
    return stripped


def _strip_clause_statements(node: ast.FunctionDef) -> ast.FunctionDef:
    clone = copy.deepcopy(node)
    clone.decorator_list = [
        decorator
        for decorator in clone.decorator_list
        if _decorator_name(decorator) not in {"pyprove", "requires", "ensures"}
    ]
    clone.body = _strip_body(clone.body)
    return clone


def _body_problem(node: ast.FunctionDef) -> str | None:
    clone = _strip_clause_statements(node)
    for statement in clone.body:
        for child in ast.walk(statement):
            if isinstance(child, _UNSUPPORTED_BODY_NODES):
                return f"unsupported construct {type(child).__name__} in v2"
            if isinstance(child, ast.Call) and isinstance(child.func, ast.Name) and child.func.id in _DYNAMIC_CALLS:
                return f"dynamic call '{child.func.id}' is unsupported in v2"
    return None


def _implementation_digest(node: ast.FunctionDef) -> str:
    clone = _strip_clause_statements(node)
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


def _find_clause_calls(node: ast.AST) -> list[tuple[str, int, int]]:
    found: list[tuple[str, int, int]] = []
    for child in ast.walk(node):
        if isinstance(child, ast.Expr):
            kind = _clause_kind(child)
            if kind is not None:
                found.append((kind, getattr(child, "lineno", 0), getattr(child, "col_offset", 0) + 1))
    return found


def _extract_signature(  # noqa: C901, PLR0912 - signature validation
    node: ast.FunctionDef,
    *,
    job: _FunctionJob,
    targeted: bool,
) -> _Signature:
    signature = _Signature()
    args = node.args
    if args.posonlyargs or args.kwonlyargs or args.vararg or args.kwarg or args.defaults or args.kw_defaults:
        signature.problem = "only plain positional parameters without defaults are supported in v2"
    for index, arg in enumerate(args.args):
        name = arg.arg
        annotation = arg.annotation
        self_like = (
            index == 0
            and job.class_name is not None
            and job.method_kind in {"instance", "class"}
            and name in {"self", "cls"}
            and annotation is None
        )
        if annotation is None:
            if self_like:
                try:
                    type_info = parse_type_text(job.class_name or "", classes=job.classes)
                except ContractSyntaxError:
                    type_info = TypeInfo(canonical=job.class_name or "Unknown", base=job.class_name or "Unknown")
                type_text = job.class_name or "Unknown"
            else:
                if targeted:
                    job.diagnostics.append(
                        Diagnostic(
                            code="PYPROVE-EXTRACT-004",
                            message=f"parameter '{name}' needs a type annotation",
                            path=job.rel,
                            line=node.lineno,
                            column=node.col_offset + 1,
                            function_id=job.function_id,
                        )
                    )
                    signature.malformed = True
                type_info = None
                type_text = "Unknown"
        else:
            type_text = ast.unparse(annotation)
            try:
                type_info = parse_type_node(annotation, classes=job.classes)
                type_text = type_info.canonical
            except ContractSyntaxError as exc:
                if targeted:
                    job.diagnostics.append(
                        Diagnostic(
                            code=exc.code,
                            message=str(exc),
                            path=job.rel,
                            line=getattr(annotation, "lineno", node.lineno),
                            column=getattr(annotation, "col_offset", 0) + 1,
                            function_id=job.function_id,
                        )
                    )
                    signature.malformed = True
                type_info = None
        if name in _RESERVED_PARAM_NAMES and signature.problem is None:
            signature.problem = f"parameter name '{name}' is reserved in v2"
        signature.params.append(Param(name, type_text))
        signature.param_types[name] = type_info
    if node.returns is None:
        if node.name == "__init__" and job.class_name is not None:
            signature.return_type = TypeInfo(canonical="None", base="None")
            signature.return_text = "None"
        elif signature.problem is None:
            signature.problem = "missing return annotation"
    else:
        return_text = ast.unparse(node.returns)
        try:
            signature.return_type = parse_type_node(node.returns, classes=job.classes)
            signature.return_text = signature.return_type.canonical
        except ContractSyntaxError as exc:
            if targeted:
                job.diagnostics.append(
                    Diagnostic(
                        code=exc.code,
                        message=str(exc),
                        path=job.rel,
                        line=getattr(node.returns, "lineno", node.lineno),
                        column=getattr(node.returns, "col_offset", 0) + 1,
                        function_id=job.function_id,
                    )
                )
                signature.malformed = True
            signature.return_text = return_text
    return signature


def _simple_expr_type(  # noqa: C901, PLR0911, PLR0912 - small literal type inference
    node: ast.expr, scope: dict[str, TypeInfo | None], classes: dict[str, dict[str, str]]
) -> TypeInfo | None:
    if isinstance(node, ast.Constant):
        if node.value is None:
            return TypeInfo(canonical="None", base="None")
        if isinstance(node.value, bool):
            return TypeInfo(canonical="bool", base="bool")
        if isinstance(node.value, int):
            return TypeInfo(canonical="int", base="int")
        if isinstance(node.value, float):
            return TypeInfo(canonical="float", base="float")
        if isinstance(node.value, str):
            return TypeInfo(canonical="str", base="str")
        return None
    if isinstance(node, ast.Name):
        return scope.get(node.id)
    if isinstance(node, (ast.Compare, ast.BoolOp)):
        return TypeInfo(canonical="bool", base="bool")
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in {"range", "len", "abs"}:
        return TypeInfo(canonical="int", base="int")
    if isinstance(node, ast.UnaryOp):
        return _simple_expr_type(node.operand, scope, classes)
    if isinstance(node, ast.BinOp):
        left = _simple_expr_type(node.left, scope, classes)
        right = _simple_expr_type(node.right, scope, classes)
        if left is not None and right is not None and left.base == "int" and right.base == "int":
            return TypeInfo(canonical="int", base="int")
        if (left is not None and left.base == "float") or (right is not None and right.base == "float"):
            return TypeInfo(canonical="float", base="float")
    return None


def _infer_iter_type(
    node: ast.expr, scope: dict[str, TypeInfo | None], classes: dict[str, dict[str, str]]
) -> TypeInfo | None:
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "range":
        return TypeInfo(canonical="int", base="int")
    iterable = _simple_expr_type(node, scope, classes)
    if iterable is None:
        return None
    if iterable.base in {"list", "set"} and iterable.args:
        return iterable.args[0]
    if iterable.base == "dict" and len(iterable.args) >= 1:
        return iterable.args[0]
    if iterable.base == "tuple" and iterable.args:
        return iterable.args[0]
    return None


def _bind_target(target: ast.expr, inferred: TypeInfo | None, scope: dict[str, TypeInfo | None]) -> None:
    if isinstance(target, ast.Name):
        if target.id not in scope or scope[target.id] is None:
            scope[target.id] = inferred
    elif isinstance(target, (ast.Tuple, ast.List)):
        for element in target.elts:
            _bind_target(element, None, scope)


def _collect_locals(
    node: ast.FunctionDef,
    signature: _Signature,
    classes: dict[str, dict[str, str]],
) -> dict[str, TypeInfo | None]:
    scope: dict[str, TypeInfo | None] = dict(signature.param_types)
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and isinstance(child.ctx, ast.Store) and child.id not in scope:
            scope[child.id] = None
    for child in ast.walk(node):
        if isinstance(child, ast.AnnAssign) and isinstance(child.target, ast.Name):
            try:
                scope[child.target.id] = parse_type_node(child.annotation, classes=classes)
            except ContractSyntaxError:
                scope[child.target.id] = None
        elif isinstance(child, ast.Assign):
            inferred = _simple_expr_type(child.value, scope, classes)
            for target in child.targets:
                _bind_target(target, inferred, scope)
        elif isinstance(child, ast.For):
            inferred = _infer_iter_type(child.iter, scope, classes)
            _bind_target(child.target, inferred, scope)
    return scope


def _spec_context(  # noqa: PLR0913 - explicit clause context
    *,
    scope: dict[str, TypeInfo | None],
    classes: dict[str, dict[str, str]],
    pure_calls: dict[str, PureCall],
    return_type: TypeInfo | None,
    allow_result: bool,
    allow_old: bool,
) -> SpecContext:
    return SpecContext(
        scope=scope,
        classes=classes,
        pure_calls=pure_calls,
        return_type=return_type,
        allow_result=allow_result,
        allow_old=allow_old,
    )


def _clause_expression(
    statement: ast.stmt,
    *,
    context: SpecContext,
    rel: str,
    function_id: str,
) -> tuple[ParsedExpression | None, Diagnostic | None]:
    kind = _clause_kind(statement)
    if kind is None or not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
        return None, None
    call = statement.value
    line = getattr(statement, "lineno", 0)
    column = getattr(statement, "col_offset", 0) + 1
    if call.keywords or any(isinstance(arg, ast.Starred) for arg in call.args) or len(call.args) != 1:
        return None, Diagnostic(
            code="PYPROVE-CONTRACT-LAMBDA",
            message=f"{kind}(...) takes exactly one lazy lambda argument",
            path=rel,
            line=line,
            column=column,
            function_id=function_id,
        )
    argument = call.args[0]
    if not isinstance(argument, ast.Lambda):
        return None, Diagnostic(
            code="PYPROVE-CONTRACT-LAMBDA",
            message=f"{kind}(...) requires a lambda argument; string contracts are not supported in v2",
            path=rel,
            line=line,
            column=column,
            function_id=function_id,
        )
    lambda_args = argument.args
    if (
        lambda_args.args
        or lambda_args.posonlyargs
        or lambda_args.kwonlyargs
        or lambda_args.vararg is not None
        or lambda_args.kwarg is not None
        or lambda_args.defaults
        or lambda_args.kw_defaults
    ):
        return None, Diagnostic(
            code="PYPROVE-CONTRACT-LAMBDA",
            message=f"{kind}(lambda: EXPR) must not declare lambda parameters",
            path=rel,
            line=line,
            column=column,
            function_id=function_id,
        )
    try:
        if kind == "variant":
            parsed = parse_measure_expression(argument.body, context=context)
        else:
            parsed = parse_spec_expression(argument.body, context=context)
    except ContractSyntaxError as exc:
        return None, Diagnostic(
            code=exc.code, message=str(exc), path=rel, line=line, column=column, function_id=function_id
        )
    return parsed, None


def _icontract_require_condition(
    decorator: ast.expr,
    *,
    context: SpecContext,
    param_names: frozenset[str],
) -> tuple[ParsedExpression | None, str | None]:
    if not isinstance(decorator, ast.Call) or not decorator.args:
        return None, "icontract require needs a lambda condition"
    argument = decorator.args[0]
    if isinstance(argument, ast.Starred) or not isinstance(argument, ast.Lambda):
        return None, "icontract require condition must be a lambda"
    lambda_args = argument.args
    names = {arg.arg for arg in (*lambda_args.posonlyargs, *lambda_args.args, *lambda_args.kwonlyargs)}
    if (
        lambda_args.vararg is not None
        or lambda_args.kwarg is not None
        or lambda_args.defaults
        or lambda_args.kw_defaults
    ):
        return None, "icontract require lambda must not declare defaults, *args or **kwargs"
    if not names <= param_names:
        return None, "icontract require lambda parameters must name function parameters"
    try:
        parsed = parse_spec_expression(argument.body, context=context)
    except ContractSyntaxError as exc:
        return None, f"icontract require condition is invalid: {exc}"
    return parsed, None


@dataclass(slots=True)
class _FunctionJob:
    node: ast.FunctionDef
    rel: str
    module: str
    qualname: str
    class_name: str | None
    method_kind: str | None
    classes: dict[str, dict[str, str]]
    pure_calls: dict[str, PureCall]
    diagnostics: list[Diagnostic]
    targeted: bool
    target: TargetConfig | None
    legacy: bool = False
    other_decorators: tuple[str, ...] = ()
    icontract_requires: tuple[ast.expr, ...] = ()
    attached_invariants: tuple[ContractRecord, ...] = ()
    struct_bases: frozenset[str] = frozenset()
    has_target_issues: bool = False

    @property
    def function_id(self) -> str:
        return f"{self.module}.{self.qualname}" if self.module else self.qualname


def _statically_finite_iter(node: ast.expr) -> bool:
    if isinstance(node, (ast.List, ast.Tuple, ast.Set, ast.Dict)):
        return True
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"range", "list", "tuple", "set"}
    )


class _FunctionBuilder:
    def __init__(self, job: _FunctionJob) -> None:
        self.job = job
        self.signature = _extract_signature(job.node, job=job, targeted=job.targeted)
        self.locals = _collect_locals(job.node, self.signature, job.classes) if job.targeted else {}
        self.state = _ContractState()
        self.prologue_variants = 0
        self.unsupported: list[str] = []

    def _diagnostic(self, code: str, message: str, node: ast.AST) -> None:
        self.job.diagnostics.append(
            Diagnostic(
                code=code,
                message=message,
                path=self.job.rel,
                line=getattr(node, "lineno", None),
                column=None if not hasattr(node, "col_offset") else getattr(node, "col_offset", 0) + 1,
                function_id=self.job.function_id,
            )
        )

    def _context(self, *, allow_result: bool, allow_old: bool, use_locals: bool = False) -> SpecContext:
        scope = dict(self.locals) if use_locals else dict(self.signature.param_types)
        return _spec_context(
            scope=scope,
            classes=self.job.classes,
            pure_calls=self.job.pure_calls,
            return_type=self.signature.return_type,
            allow_result=allow_result,
            allow_old=allow_old,
        )

    def _extract_clause(self, statement: ast.stmt, kind: str, context: SpecContext, loop: int | None) -> bool:
        parsed, diagnostic = _clause_expression(
            statement,
            context=context,
            rel=self.job.rel,
            function_id=self.job.function_id,
        )
        if diagnostic is not None:
            self.job.diagnostics.append(diagnostic)
            self.state.malformed = True
            return False
        if parsed is None:
            return False
        self._append_contract(kind, parsed, statement, loop)
        return True

    def _append_contract(self, kind: str, parsed: ParsedExpression, node: ast.AST, loop: int | None) -> None:
        ordinal = self.state.ordinals[kind]
        self.state.ordinals[kind] = ordinal + 1
        record = ContractRecord(
            kind=kind,
            ordinal=ordinal,
            expression=parsed.source,
            canonical=parsed.canonical,
            digest=digest_obj({"version": CANONICAL_VERSION, "kind": kind, "canonical": parsed.canonical}),
            file=self.job.rel,
            line=getattr(node, "lineno", 0),
            column=getattr(node, "col_offset", 0) + 1,
            loop=loop,
        )
        self.state.contracts.append(record)
        self.state.features.update(parsed.features)

    def _extract_icontract_requires(self) -> None:
        if not self.job.icontract_requires:
            return
        context = self._context(allow_result=False, allow_old=False)
        param_names = frozenset(self.signature.param_types)
        for decorator in self.job.icontract_requires:
            parsed, problem = _icontract_require_condition(decorator, context=context, param_names=param_names)
            if problem is not None:
                self.unsupported.append(problem)
                self.state.malformed = True
                continue
            if parsed is not None:
                self._append_contract("requires", parsed, decorator, loop=None)

    def _scan_statements(self, statements: Sequence[ast.stmt]) -> None:
        for statement in statements:
            kind = _clause_kind(statement)
            if kind is not None:
                self._diagnostic(
                    "PYPROVE-CONTRACT-PLACEMENT",
                    f"{kind}(...) is not at the head of its target body",
                    statement,
                )
                self.state.malformed = True
                continue
            if isinstance(statement, (ast.While, ast.For)):
                self._extract_loop(statement)
            elif isinstance(statement, ast.If):
                self._scan_statements(statement.body)
                self._scan_statements(statement.orelse)

    def _extract_loop(self, statement: ast.While | ast.For) -> None:
        loop_ordinal = self.state.loop_counter
        self.state.loop_counter += 1
        self.state.features.add("loops")
        invariants = 0
        variants = 0
        head = 0
        while head < len(statement.body) and _clause_kind(statement.body[head]) in _LOOP_KINDS:
            clause = statement.body[head]
            kind = _clause_kind(clause)
            if kind is not None:
                context = self._context(allow_result=False, allow_old=False, use_locals=True)
                if self._extract_clause(clause, kind, context, loop_ordinal):
                    if kind == "invariant":
                        invariants += 1
                    else:
                        variants += 1
            head += 1
        self._scan_statements(statement.body[head:])
        self._scan_statements(statement.orelse)
        if invariants == 0:
            self._diagnostic(
                "PYPROVE-CONTRACT-MISSING-INVARIANT",
                "loop needs at least one invariant(...) at body head",
                statement,
            )
            self.state.malformed = True
        if variants > 1:
            self._diagnostic(
                "PYPROVE-CONTRACT-DUPLICATE-VARIANT",
                "loop must declare at most one variant(...) measure",
                statement,
            )
            self.state.malformed = True
        elif variants == 0 and not (isinstance(statement, ast.For) and _statically_finite_iter(statement.iter)):
            self._diagnostic(
                "PYPROVE-CONTRACT-MISSING-VARIANT",
                "loop needs variant(...) at body head unless its iterable is statically finite",
                statement,
            )
            self.state.malformed = True
        if invariants:
            self.state.features.add("loop_invariants")
        if variants:
            self.state.features.add("variants")

    def _extract_prologue(self) -> None:
        body = self.job.node.body
        index = 0
        if (
            body
            and isinstance(body[0], ast.Expr)
            and isinstance(body[0].value, ast.Constant)
            and isinstance(body[0].value.value, str)
        ):
            index = 1
        while index < len(body):
            statement = body[index]
            kind = _clause_kind(statement)
            if kind is None:
                break
            if kind == "invariant":
                self._diagnostic(
                    "PYPROVE-CONTRACT-PLACEMENT",
                    "invariant(...) is only allowed at loop body head or class body",
                    statement,
                )
                self.state.malformed = True
                index += 1
                continue
            context = self._context(allow_result=kind == "ensures", allow_old=kind == "ensures")
            parsed = self._extract_clause(statement, kind, context, loop=None)
            if parsed and kind == "variant":
                self.prologue_variants += 1
            index += 1
        self._scan_statements(body[index:])

    def _is_recursive(self) -> bool:
        name = self.job.node.name
        for child in ast.walk(self.job.node):
            if not isinstance(child, ast.Call):
                continue
            if isinstance(child.func, ast.Name) and child.func.id == name:
                return True
            if (
                isinstance(child.func, ast.Attribute)
                and child.func.attr == name
                and isinstance(child.func.value, ast.Name)
                and child.func.value.id in {"self", "cls"}
            ):
                return True
        return False

    def _check_recursion(self) -> None:
        self.recursive = self._is_recursive()
        if self.recursive:
            self.state.features.add("recursion")
            if self.prologue_variants == 0:
                self._diagnostic(
                    "PYPROVE-CONTRACT-MISSING-VARIANT",
                    "recursive function needs a prologue variant(...) measure",
                    self.job.node,
                )
                self.state.malformed = True
            elif self.prologue_variants > 1:
                self._diagnostic(
                    "PYPROVE-CONTRACT-DUPLICATE-VARIANT",
                    "recursive function must declare at most one prologue variant(...) measure",
                    self.job.node,
                )
                self.state.malformed = True
        elif self.prologue_variants:
            self._diagnostic(
                "PYPROVE-CONTRACT-VARIANT-PLACEMENT",
                "prologue variant(...) is only valid for a recursive function",
                self.job.node,
            )
            self.state.malformed = True

    def _collect_features(self) -> None:
        if any(isinstance(child, (ast.For, ast.While)) for child in ast.walk(self.job.node)):
            self.state.features.add("loops")
        if self.job.class_name is not None:
            self.state.features.update({"methods", "classes"})
            if self.job.method_kind == "instance":
                self.state.features.add("instance_methods")
        if self.job.attached_invariants:
            self.state.features.add("class_invariant")
        if self.signature.return_type is not None and self.signature.return_type.base in self.job.struct_bases:
            self.state.features.add("structs")
        if self.job.target is not None:
            if self.job.target.pure:
                self.state.features.add("pure")
            if self.job.target.predicate:
                self.state.features.add("predicate")

    def _build_unmarked(self) -> FunctionRecord:
        job = self.job
        clause_calls = _find_clause_calls(job.node)
        for _kind, line, column in clause_calls:
            job.diagnostics.append(
                Diagnostic(
                    code="PYPROVE-CONTRACT-NO-TARGET",
                    message="contract clause needs an explicit @pyprove target decorator",
                    path=job.rel,
                    line=line,
                    column=column,
                    function_id=job.function_id,
                )
            )
        reasons: list[str] = []
        if job.legacy:
            reasons.append("legacy v0.1 string contract decorator")
        if clause_calls:
            reasons.append("contract clause without @pyprove target")
        if job.other_decorators:
            reasons.append("non-pyprove decorators are unsupported in v2")
        return FunctionRecord(
            module=job.module,
            name=job.node.name,
            qualname=job.qualname,
            path=job.rel,
            line=job.node.lineno,
            column=job.node.col_offset + 1,
            params=tuple(self.signature.params),
            return_type=self.signature.return_text,
            contracts=(),
            implementation_digest=_implementation_digest(job.node),
            supported=not reasons,
            unsupported_reason="; ".join(reasons) if reasons else None,
            target=None,
            class_name=job.class_name,
            method_kind=job.method_kind,
            features=(),
        )

    def build(self) -> FunctionRecord:
        job = self.job
        if not job.targeted:
            return self._build_unmarked()
        if job.legacy:
            self.unsupported.append("legacy v0.1 string contract decorator")
        if job.other_decorators:
            self.unsupported.append("non-pyprove decorators are unsupported in v2")
        if job.has_target_issues:
            self.unsupported.append("invalid pyprove options")
        if self.signature.problem is not None:
            self.unsupported.append(self.signature.problem)
        if self.signature.malformed:
            self.state.malformed = True
        body_problem = _body_problem(job.node)
        if body_problem is not None:
            self.unsupported.append(body_problem)
        if job.attached_invariants:
            self.state.contracts.extend(job.attached_invariants)
            self.state.features.add("class_invariant")
        self._extract_icontract_requires()
        self._extract_prologue()
        self._check_recursion()
        self._collect_features()
        if self.state.malformed:
            self.unsupported.append("contract extraction failed")
        return FunctionRecord(
            module=job.module,
            name=job.node.name,
            qualname=job.qualname,
            path=job.rel,
            line=job.node.lineno,
            column=job.node.col_offset + 1,
            params=tuple(self.signature.params),
            return_type=self.signature.return_text,
            contracts=tuple(self.state.contracts),
            implementation_digest=_implementation_digest(job.node),
            supported=not self.unsupported,
            unsupported_reason="; ".join(self.unsupported) if self.unsupported else None,
            target=job.target,
            class_name=job.class_name,
            method_kind=job.method_kind,
            features=tuple(sorted(self.state.features)),
        )


def _class_invariant_expression(
    statement: ast.stmt,
    *,
    context: SpecContext,
    rel: str,
    function_id: str,
) -> tuple[ParsedExpression | None, Diagnostic | None]:
    if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
        return None, None
    call = statement.value
    line = getattr(statement, "lineno", 0)
    column = getattr(statement, "col_offset", 0) + 1
    if call.keywords or any(isinstance(arg, ast.Starred) for arg in call.args) or len(call.args) != 1:
        return None, Diagnostic(
            code="PYPROVE-CONTRACT-LAMBDA",
            message="class invariant(...) takes exactly one lambda(self) argument",
            path=rel,
            line=line,
            column=column,
            function_id=function_id,
        )
    argument = call.args[0]
    if not isinstance(argument, ast.Lambda):
        return None, Diagnostic(
            code="PYPROVE-CONTRACT-LAMBDA",
            message="class invariant(...) requires lambda self: EXPR",
            path=rel,
            line=line,
            column=column,
            function_id=function_id,
        )
    lambda_args = argument.args
    if (
        len(lambda_args.args) != 1
        or lambda_args.args[0].arg != "self"
        or lambda_args.posonlyargs
        or lambda_args.kwonlyargs
        or lambda_args.vararg is not None
        or lambda_args.kwarg is not None
        or lambda_args.defaults
        or lambda_args.kw_defaults
    ):
        return None, Diagnostic(
            code="PYPROVE-CONTRACT-LAMBDA",
            message="class invariant lambda must declare exactly one parameter named self",
            path=rel,
            line=line,
            column=column,
            function_id=function_id,
        )
    try:
        parsed = parse_spec_expression(argument.body, context=context)
    except ContractSyntaxError as exc:
        return None, Diagnostic(
            code=exc.code, message=str(exc), path=rel, line=line, column=column, function_id=function_id
        )
    return parsed, None


def _class_fields_record(scan: _ClassScan) -> tuple[FieldRecord, ...]:
    return tuple(FieldRecord(name=name, ty=ty) for name, ty in scan.fields.items())


def _method_kind(node: ast.FunctionDef) -> str:
    for decorator in node.decorator_list:
        name = _decorator_name(decorator)
        if name == "staticmethod":
            return "static"
        if name == "classmethod":
            return "class"
    return "instance"


def _merge_target_configs(base: TargetConfig | None, override: TargetConfig | None) -> TargetConfig:
    if base is not None and override is not None:
        merged = base.merged(override)
        return TargetConfig(
            backend=merged.backend,
            backends=merged.backends,
            timeout_ms=merged.timeout_ms,
            preflight=merged.preflight,
            options=merged.options,
            pure=merged.pure,
            predicate=merged.predicate,
            enabled=True,
        )
    if base is not None:
        return TargetConfig(
            backend=base.backend,
            backends=base.backends,
            timeout_ms=base.timeout_ms,
            preflight=base.preflight,
            options=base.options,
            pure=base.pure,
            predicate=base.predicate,
            enabled=True,
        )
    if override is not None:
        return TargetConfig(
            backend=override.backend,
            backends=override.backends,
            timeout_ms=override.timeout_ms,
            preflight=override.preflight,
            options=override.options,
            pure=override.pure,
            predicate=override.predicate,
            enabled=True,
        )
    return TargetConfig(enabled=True)


def _check_class_structure(
    scan: _ClassScan,
    *,
    diagnostics: list[Diagnostic],
) -> None:
    node = scan.node
    class_id = f"{scan.module}.{scan.qualname}" if scan.module else scan.qualname
    bases = [base for base in node.bases if not (isinstance(base, ast.Name) and base.id == "object")]
    if scan.parse.decorated and bases:
        diagnostics.append(
            Diagnostic(
                code="PYPROVE-EXTRACT-INHERITANCE",
                message="inherited classes are unsupported for @pyprove targets",
                path=scan.rel,
                line=node.lineno,
                column=node.col_offset + 1,
                function_id=class_id,
            )
        )
    if scan.parse.decorated and scan.parse.other_decorators:
        diagnostics.append(
            Diagnostic(
                code="PYPROVE-EXTRACT-DECORATOR",
                message="non-pyprove class decorators are unsupported except dataclass",
                path=scan.rel,
                line=node.lineno,
                column=node.col_offset + 1,
                function_id=class_id,
            )
        )
    for statement in node.body:
        if not isinstance(statement, ast.ClassDef):
            continue
        nested_parse = _parse_target_decorators(statement, bindings=scan.bindings)
        _emit_issues(
            nested_parse,
            rel=scan.rel,
            module=scan.module,
            qualname=f"{scan.qualname}.{statement.name}",
            diagnostics=diagnostics,
            fallback_line=statement.lineno,
            fallback_column=statement.col_offset + 1,
        )
        if nested_parse.decorated or nested_parse.legacy or scan.parse.decorated:
            diagnostics.append(
                Diagnostic(
                    code="PYPROVE-EXTRACT-NESTED-CLASS",
                    message="nested classes are unsupported in v2 targets",
                    path=scan.rel,
                    line=statement.lineno,
                    column=statement.col_offset + 1,
                    function_id=class_id,
                )
            )


def _extract_class(  # noqa: C901, PLR0912, PLR0915 - class extraction stages
    scan: _ClassScan,
    *,
    classes: dict[str, dict[str, str]],
    pure_calls: dict[str, PureCall],
    diagnostics: list[Diagnostic],
    struct_bases: frozenset[str],
) -> tuple[ClassRecord, list[FunctionRecord]]:
    node = scan.node
    class_id = f"{scan.module}.{scan.qualname}" if scan.module else scan.qualname
    _emit_issues(
        scan.parse,
        rel=scan.rel,
        module=scan.module,
        qualname=scan.qualname,
        diagnostics=diagnostics,
        fallback_line=node.lineno,
        fallback_column=node.col_offset + 1,
    )
    _check_class_structure(scan, diagnostics=diagnostics)
    try:
        class_type = parse_type_text(scan.qualname, classes=classes)
    except ContractSyntaxError:
        class_type = TypeInfo(canonical=scan.qualname, base=scan.qualname)
    class_cfg = scan.parse.config
    class_active = scan.parse.decorated and class_cfg is not None and class_cfg.enabled
    invariant_context = _spec_context(
        scope={"self": class_type},
        classes=classes,
        pure_calls=pure_calls,
        return_type=None,
        allow_result=False,
        allow_old=False,
    )
    invariants: list[ContractRecord] = []
    invariant_ordinal = 0
    seen_method = False
    malformed_invariants = False
    for statement in node.body:
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef)):
            seen_method = True
            continue
        kind = _clause_kind(statement)
        if kind is None:
            continue
        if kind != "invariant":
            diagnostics.append(
                Diagnostic(
                    code="PYPROVE-CONTRACT-PLACEMENT",
                    message=f"{kind}(...) is only allowed at function/method prologue or loop body head",
                    path=scan.rel,
                    line=getattr(statement, "lineno", node.lineno),
                    column=getattr(statement, "col_offset", 0) + 1,
                    function_id=class_id,
                )
            )
            malformed_invariants = True
            continue
        if not scan.parse.decorated:
            diagnostics.append(
                Diagnostic(
                    code="PYPROVE-CONTRACT-NO-TARGET",
                    message="class invariant(...) needs an explicit @pyprove decorator on the class",
                    path=scan.rel,
                    line=getattr(statement, "lineno", node.lineno),
                    column=getattr(statement, "col_offset", 0) + 1,
                    function_id=class_id,
                )
            )
            malformed_invariants = True
            continue
        if seen_method:
            diagnostics.append(
                Diagnostic(
                    code="PYPROVE-CONTRACT-PLACEMENT",
                    message="class invariant(...) must appear before methods in the class body",
                    path=scan.rel,
                    line=getattr(statement, "lineno", node.lineno),
                    column=getattr(statement, "col_offset", 0) + 1,
                    function_id=class_id,
                )
            )
            malformed_invariants = True
            continue
        parsed, diagnostic = _class_invariant_expression(
            statement,
            context=invariant_context,
            rel=scan.rel,
            function_id=class_id,
        )
        if diagnostic is not None:
            diagnostics.append(diagnostic)
            malformed_invariants = True
            continue
        if parsed is None:
            continue
        invariants.append(
            ContractRecord(
                kind="class_invariant",
                ordinal=invariant_ordinal,
                expression=parsed.source,
                canonical=parsed.canonical,
                digest=digest_obj(
                    {"version": CANONICAL_VERSION, "kind": "class_invariant", "canonical": parsed.canonical}
                ),
                file=scan.rel,
                line=getattr(statement, "lineno", node.lineno),
                column=getattr(statement, "col_offset", 0) + 1,
            )
        )
        invariant_ordinal += 1
    del malformed_invariants
    method_records: list[FunctionRecord] = []
    method_qualnames: list[str] = []
    for statement in node.body:
        if isinstance(statement, ast.AsyncFunctionDef):
            method_parse = _parse_target_decorators(statement, bindings=scan.bindings)
            method_id = (
                f"{scan.module}.{scan.qualname}.{statement.name}"
                if scan.module
                else f"{scan.qualname}.{statement.name}"
            )
            _emit_issues(
                method_parse,
                rel=scan.rel,
                module=scan.module,
                qualname=f"{scan.qualname}.{statement.name}",
                diagnostics=diagnostics,
                fallback_line=statement.lineno,
                fallback_column=statement.col_offset + 1,
            )
            if method_parse.decorated or method_parse.legacy:
                diagnostics.append(
                    Diagnostic(
                        code="PYPROVE-EXTRACT-003",
                        message="async methods are unsupported in v2",
                        path=scan.rel,
                        line=statement.lineno,
                        column=statement.col_offset + 1,
                        function_id=method_id,
                    )
                )
            continue
        if not isinstance(statement, ast.FunctionDef):
            continue
        method_parse = _parse_target_decorators(statement, bindings=scan.bindings)
        method_qualname = f"{scan.qualname}.{statement.name}"
        method_id = f"{scan.module}.{method_qualname}" if scan.module else method_qualname
        _emit_issues(
            method_parse,
            rel=scan.rel,
            module=scan.module,
            qualname=method_qualname,
            diagnostics=diagnostics,
            fallback_line=statement.lineno,
            fallback_column=statement.col_offset + 1,
        )
        method_kind = _method_kind(statement)
        method_cfg = method_parse.config
        if method_cfg is not None and method_parse.decorated and not method_cfg.enabled:
            continue
        explicit = method_parse.decorated and method_cfg is not None
        default_include = (
            class_active
            and method_kind == "instance"
            and (statement.name == "__init__" or not statement.name.startswith("_"))
        )
        if not explicit and not default_include:
            for _kind, line, column in _find_clause_calls(statement):
                diagnostics.append(
                    Diagnostic(
                        code="PYPROVE-CONTRACT-NO-TARGET",
                        message="contract clause needs an explicit @pyprove target decorator",
                        path=scan.rel,
                        line=line,
                        column=column,
                        function_id=method_id,
                    )
                )
            continue
        config = _merge_target_configs(
            class_cfg if scan.parse.decorated else None,
            method_cfg if explicit else None,
        )
        attached = tuple(invariants) if class_active and method_kind == "instance" else ()
        job = _FunctionJob(
            node=statement,
            rel=scan.rel,
            module=scan.module,
            qualname=method_qualname,
            class_name=scan.qualname,
            method_kind=method_kind,
            classes=classes,
            pure_calls=pure_calls,
            diagnostics=diagnostics,
            targeted=True,
            target=config,
            legacy=method_parse.legacy,
            other_decorators=method_parse.other_decorators,
            icontract_requires=method_parse.icontract_requires,
            attached_invariants=attached,
            struct_bases=struct_bases,
            has_target_issues=bool(method_parse.issues),
        )
        method_records.append(_FunctionBuilder(job).build())
        method_qualnames.append(method_qualname)
    class_record = ClassRecord(
        module=scan.module,
        name=node.name,
        qualname=scan.qualname,
        path=scan.rel,
        line=node.lineno,
        column=node.col_offset + 1,
        fields=_class_fields_record(scan),
        invariants=tuple(invariants),
        decorated=scan.parse.decorated,
        struct=scan.dataclass_flag or bool(scan.fields),
        methods=tuple(method_qualnames),
    )
    return class_record, method_records


def _build_pure_calls(  # noqa: C901 - registry scan
    module_infos: list[_ModuleInfo],
    target_cache: dict[int, _TargetParse],
) -> dict[str, PureCall]:
    counts: dict[str, int] = {}
    for info in module_infos:
        for node in info.tree.body:
            if isinstance(node, ast.FunctionDef):
                counts[node.name] = counts.get(node.name, 0) + 1
    candidates: list[tuple[str, PureCall]] = []
    for info in module_infos:
        for node in info.tree.body:
            if not isinstance(node, ast.FunctionDef):
                continue
            parse = target_cache.get(id(node))
            if parse is None or parse.config is None or parse.legacy or not parse.config.enabled:
                continue
            config = parse.config
            if not (config.pure or config.predicate):
                continue
            args = node.args.args
            min_args = max(0, len(args) - len(node.args.defaults))
            max_args = None if node.args.vararg is not None else len(args)
            returns_bool = config.predicate or (node.returns is not None and ast.unparse(node.returns) == "bool")
            candidates.append((node.name, PureCall(node.name, min_args, max_args, returns_bool)))
    pure_calls: dict[str, PureCall] = {}
    for name, call in candidates:
        if counts.get(name, 0) == 1 and name not in pure_calls:
            pure_calls[name] = call
    return pure_calls


def _struct_base_names(scans: dict[str, list[_ClassScan]]) -> frozenset[str]:
    names: set[str] = set()
    for module_scans in scans.values():
        for scan in module_scans:
            if scan.dataclass_flag or scan.fields:
                names.add(scan.node.name)
                names.add(f"{scan.module}.{scan.qualname}" if scan.module else scan.qualname)
    return frozenset(names)


def extract_project(  # noqa: C901, PLR0912, PLR0915 - project extraction stages
    root: str | Path,
    *,
    paths: tuple[str, ...] = (".",),
    extra_closure_files: tuple[str, ...] = ("pyproject.toml", "uv.lock"),
) -> ExtractionResult:
    """Extract v2 contracts, classes and implementation digests for one project root."""
    root_path = Path(root).resolve()
    files = discover_python_files(root_path, paths)
    diagnostics: list[Diagnostic] = []
    functions: list[FunctionRecord] = []
    classes_out: list[ClassRecord] = []
    declarations: list[str] = []
    closure_entries: list[dict[str, str]] = []
    static_closed = True
    module_infos: list[_ModuleInfo] = []
    class_scans: dict[str, list[_ClassScan]] = {}
    target_cache: dict[int, _TargetParse] = {}
    for rel, path in files:
        closure_entries.append({"path": rel, "digest": digest_file(path)})
        try:
            source = path.read_bytes().decode("utf-8")
            tree = ast.parse(source, filename=rel)
        except (UnicodeDecodeError, SyntaxError) as exc:
            diagnostics.append(Diagnostic(code="PYPROVE-EXTRACT-001", message=f"cannot parse {rel}: {exc}", path=rel))
            static_closed = False
            continue
        module = module_name_for(Path(rel))
        bindings = _module_bindings(tree)
        info = _ModuleInfo(rel=rel, module=module, tree=tree, source=source, imports=_module_imports(tree))
        module_infos.append(info)
        declarations.append(_declaration_digest(tree))
        if not _module_static_closed(tree):
            static_closed = False
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                target_cache[id(node)] = _parse_target_decorators(node, bindings=bindings)
            if isinstance(node, ast.ClassDef):
                scan = _ClassScan(
                    rel=rel,
                    module=module,
                    qualname=node.name,
                    node=node,
                    fields=_collect_class_fields(node),
                    dataclass_flag=_has_dataclass_decorator(node),
                    parse=target_cache[id(node)],
                    bindings=bindings,
                )
                class_scans.setdefault(module, []).append(scan)
    global_class_map = _build_class_map(class_scans)
    struct_bases = _struct_base_names(class_scans)
    pure_calls = _build_pure_calls(module_infos, target_cache)
    for info in module_infos:
        local_scans = class_scans.get(info.module, [])
        classes = _module_class_map(info, local_scans, global_class_map)
        scans_by_id = {id(scan.node): scan for scan in local_scans}
        for node in info.tree.body:
            if isinstance(node, ast.AsyncFunctionDef):
                parse = target_cache[id(node)]
                _emit_issues(
                    parse,
                    rel=info.rel,
                    module=info.module,
                    qualname=node.name,
                    diagnostics=diagnostics,
                    fallback_line=node.lineno,
                    fallback_column=node.col_offset + 1,
                )
                if parse.decorated or parse.legacy:
                    diagnostics.append(
                        Diagnostic(
                            code="PYPROVE-EXTRACT-003",
                            message="async functions are unsupported in v2",
                            path=info.rel,
                            line=node.lineno,
                            column=node.col_offset + 1,
                            function_id=f"{info.module}.{node.name}" if info.module else node.name,
                        )
                    )
                continue
            if isinstance(node, ast.FunctionDef):
                parse = target_cache[id(node)]
                _emit_issues(
                    parse,
                    rel=info.rel,
                    module=info.module,
                    qualname=node.name,
                    diagnostics=diagnostics,
                    fallback_line=node.lineno,
                    fallback_column=node.col_offset + 1,
                )
                config = parse.config
                if parse.decorated and config is not None and not config.enabled:
                    continue
                targeted = parse.decorated and config is not None
                job = _FunctionJob(
                    node=node,
                    rel=info.rel,
                    module=info.module,
                    qualname=node.name,
                    class_name=None,
                    method_kind=None,
                    classes=classes,
                    pure_calls=pure_calls,
                    diagnostics=diagnostics,
                    targeted=targeted,
                    target=config if targeted else None,
                    legacy=parse.legacy,
                    other_decorators=parse.other_decorators,
                    icontract_requires=parse.icontract_requires,
                    struct_bases=struct_bases,
                    has_target_issues=bool(parse.issues),
                )
                functions.append(_FunctionBuilder(job).build())
                continue
            if isinstance(node, ast.ClassDef):
                scan = scans_by_id.get(id(node))
                if scan is None:
                    continue
                class_record, method_records = _extract_class(
                    scan,
                    classes=classes,
                    pure_calls=pure_calls,
                    diagnostics=diagnostics,
                    struct_bases=struct_bases,
                )
                classes_out.append(class_record)
                functions.extend(method_records)
    for extra in extra_closure_files:
        extra_path = root_path / extra
        if extra_path.is_file():
            closure_entries.append({"path": extra, "digest": digest_file(extra_path)})
    closure_digest = digest_obj(sorted(closure_entries, key=lambda item: item["path"]))
    declarations_digest = digest_obj(sorted(declarations))
    functions.sort(key=lambda record: record.item_path)
    classes_out.sort(key=lambda record: record.item_path)
    diagnostics.sort(key=lambda diagnostic: diagnostic.sort_key())
    return ExtractionResult(
        root=root_path,
        functions=tuple(functions),
        diagnostics=tuple(diagnostics),
        files=tuple(rel for rel, _ in files),
        closure_digest=closure_digest,
        declarations_digest=declarations_digest,
        static_closed=static_closed,
        classes=tuple(classes_out),
    )


def function_source_digest(source: str) -> str:
    """Return a stable digest for function source text."""
    return digest_text(source)
