"""Safe contract expression grammar validation and canonicalization."""

from __future__ import annotations

import ast
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Never, override

from pyprove.errors import ContractError

if TYPE_CHECKING:
    from collections.abc import Iterable

_PORTABLE_BINOPS: tuple[type[ast.operator], ...] = (
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.BitAnd,
    ast.BitOr,
    ast.BitXor,
    ast.LShift,
    ast.RShift,
)
_PORTABLE_UNARY: tuple[type[ast.unaryop], ...] = (ast.UAdd, ast.USub, ast.Not, ast.Invert)
_PORTABLE_CMP: tuple[type[ast.cmpop], ...] = (
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.Is,
    ast.IsNot,
)
_PURE_CALLS = frozenset({"abs", "min", "max"})
_RESERVED = frozenset({"result", "old"})


class ContractSyntaxError(ContractError):
    """Contract expression syntax or validation error."""

    def __init__(self, message: str, *, code: str = "PYPROVE-CONTRACT-SYNTAX") -> None:
        """Create a contract syntax error with the given diagnostic code."""
        super().__init__(message, code=code)


@dataclass(frozen=True, slots=True)
class ParsedExpression:
    """Canonical form and static facts of one validated contract expression."""

    source: str
    canonical: str
    names: frozenset[str]
    uses_result: bool
    uses_old: bool
    uses_quantifiers: bool = False
    uses_typed: bool = False
    uses_type_domains: bool = False
    features: frozenset[str] = frozenset()


def _fail(message: str, *, code: str = "PYPROVE-CONTRACT-SYNTAX") -> ContractSyntaxError:
    return ContractSyntaxError(message, code=code)


class _Validator(ast.NodeVisitor):
    def __init__(self, params: frozenset[str], *, allow_result: bool, allow_old: bool) -> None:
        """Initialize the validator with allowed names and helper flags."""
        self.params = params
        self.allow_result = allow_result
        self.allow_old = allow_old
        self.names: set[str] = set()
        self.uses_result = False
        self.uses_old = False

    @override
    def visit_Expression(self, node: ast.Expression) -> None:
        """Validate an expression wrapper node."""
        self.visit(node.body)

    @override
    def visit_Constant(self, node: ast.Constant) -> None:
        """Accept only portable scalar literal types."""
        if not isinstance(node.value, (bool, int, float, str, type(None))):
            msg = f"unsupported literal type {type(node.value).__name__}"
            raise _fail(msg, code="PYPROVE-CONTRACT-LITERAL")

    @override
    def visit_Name(self, node: ast.Name) -> None:
        """Validate a name reference and record it in the name set."""
        if not isinstance(node.ctx, ast.Load):
            msg = "only value references are allowed in contracts"
            raise _fail(msg)
        if node.id == "result":
            if not self.allow_result:
                msg = "'result' is only allowed in an ensures clause"
                raise _fail(msg, code="PYPROVE-CONTRACT-RESULT")
            self.uses_result = True
        elif node.id in _RESERVED:
            msg = f"'{node.id}' may only be called as a contract helper"
            raise _fail(msg, code="PYPROVE-CONTRACT-NAME")
        elif node.id not in self.params:
            msg = f"unknown name '{node.id}' in contract"
            raise _fail(msg, code="PYPROVE-CONTRACT-UNKNOWN-NAME")
        self.names.add(node.id)

    @override
    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
        """Validate a unary operator and recurse into its operand."""
        if not isinstance(node.op, _PORTABLE_UNARY):
            msg = f"unsupported unary operator {type(node.op).__name__}"
            raise _fail(msg, code="PYPROVE-CONTRACT-OPERATOR")
        self.visit(node.operand)

    @override
    def visit_BinOp(self, node: ast.BinOp) -> None:
        """Validate a binary operator and recurse into both operands."""
        if not isinstance(node.op, _PORTABLE_BINOPS):
            msg = f"unsupported binary operator {type(node.op).__name__}"
            raise _fail(msg, code="PYPROVE-CONTRACT-OPERATOR")
        self.visit(node.left)
        self.visit(node.right)

    @override
    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        """Validate a boolean operator and all its values."""
        if not isinstance(node.op, (ast.And, ast.Or)):
            msg = "unsupported boolean operator"
            raise _fail(msg, code="PYPROVE-CONTRACT-OPERATOR")
        for value in node.values:
            self.visit(value)

    @override
    def visit_Compare(self, node: ast.Compare) -> None:
        """Validate a comparison chain and all operands."""
        if any(not isinstance(op, _PORTABLE_CMP) for op in node.ops):
            msg = "unsupported comparison operator"
            raise _fail(msg, code="PYPROVE-CONTRACT-OPERATOR")
        self.visit(node.left)
        for comparator in node.comparators:
            self.visit(comparator)

    @override
    def visit_Call(self, node: ast.Call) -> None:
        """Validate a pure helper or old(...) call."""
        if node.keywords:
            msg = "keyword arguments are not allowed in contracts"
            raise _fail(msg, code="PYPROVE-CONTRACT-CALL")
        if any(isinstance(arg, ast.Starred) for arg in node.args):
            msg = "starred arguments are not allowed in contracts"
            raise _fail(msg, code="PYPROVE-CONTRACT-CALL")
        if not isinstance(node.func, ast.Name):
            msg = "only direct calls to contract helpers are allowed"
            raise _fail(msg, code="PYPROVE-CONTRACT-CALL")
        name = node.func.id
        if name == "old":
            if not self.allow_old:
                msg = "'old(...)' is only allowed in an ensures clause"
                raise _fail(msg, code="PYPROVE-CONTRACT-OLD")
            if len(node.args) != 1 or not isinstance(node.args[0], ast.Name) or node.args[0].id not in self.params:
                msg = "'old(...)' takes one parameter name"
                raise _fail(msg, code="PYPROVE-CONTRACT-OLD")
            self.uses_old = True
            self.names.add(node.args[0].id)
            return
        if name not in _PURE_CALLS:
            msg = f"unsupported call '{name}' in contract"
            raise _fail(msg, code="PYPROVE-CONTRACT-CALL")
        if len(node.args) < 1:
            msg = f"'{name}' needs at least one argument"
            raise _fail(msg, code="PYPROVE-CONTRACT-CALL")
        for arg in node.args:
            self.visit(arg)

    @override
    def generic_visit(self, node: ast.AST) -> None:
        """Reject any AST node outside the contract grammar subset."""
        allowed = (
            ast.Expression,
            ast.Constant,
            ast.Name,
            ast.UnaryOp,
            ast.BinOp,
            ast.BoolOp,
            ast.Compare,
            ast.Call,
            ast.Load,
            ast.And,
            ast.Or,
            ast.operator,
            ast.unaryop,
            ast.cmpop,
        )
        if not isinstance(node, allowed):
            msg = f"unsupported expression construct {type(node).__name__}"
            raise _fail(msg, code="PYPROVE-CONTRACT-UNSUPPORTED")
        super().generic_visit(node)


def parse_expression(
    expression: str,
    *,
    params: Iterable[str] = (),
    allow_result: bool = False,
    allow_old: bool = False,
) -> ParsedExpression:
    """Validate and canonicalize one contract expression string."""
    if not isinstance(expression, str) or not expression.strip():
        msg = "contract expression must be a non-empty string"
        raise _fail(msg, code="PYPROVE-CONTRACT-EMPTY")
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError as exc:
        msg = f"invalid contract expression: {exc.msg}"
        raise ContractSyntaxError(msg, code="PYPROVE-CONTRACT-SYNTAX") from exc
    validator = _Validator(frozenset(params), allow_result=allow_result, allow_old=allow_old)
    validator.visit(tree)
    return ParsedExpression(
        source=expression.strip(),
        canonical=ast.unparse(tree),
        names=frozenset(validator.names),
        uses_result=validator.uses_result,
        uses_old=validator.uses_old,
    )


def parse_tree(expression: str) -> ast.Expression:
    """Parse a canonical expression without applying parameter validation."""
    try:
        return ast.parse(expression.strip(), mode="eval")
    except SyntaxError as exc:
        msg = f"invalid contract expression: {exc.msg}"
        raise ContractSyntaxError(msg, code="PYPROVE-CONTRACT-SYNTAX") from exc


def is_literal_boolean(expression: str, *, value: bool) -> bool:
    """Return whether expression is exactly the literal boolean value."""
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError:
        return False
    return isinstance(tree.body, ast.Constant) and tree.body.value is value


CONTRACT_VERSION = "pyprove.contract.v2"
CANONICAL_VERSION = "pyprove.canonical.v2"

_SCALAR_TYPE_NAMES = frozenset({"int", "float", "bool", "str", "None"})
_CONTAINER_TYPES = frozenset({"list", "set", "dict", "tuple", "Optional", "Union"})
_TYPING_ALIASES = {
    "List": "list",
    "Set": "set",
    "Dict": "dict",
    "Tuple": "tuple",
    "Optional": "Optional",
    "Union": "Union",
}
_TYPE_ARITY = {
    "list": (1, 1),
    "set": (1, 1),
    "dict": (2, 2),
    "Optional": (1, 1),
    "tuple": (1, None),
    "Union": (2, None),
}
_RESERVED_SPEC_NAMES = frozenset(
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
        "pyprove",
        "self",
    }
)
_SPEC_HELPER_CALLS = frozenset({"result", "old", "forall", "exists", "implies", "iff", "let", "typed"})
_SAFE_SPEC_CALLS = frozenset({"abs", "min", "max", "len"})
_SPEC_BIN_OPS = (
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
    ast.BitAnd,
    ast.BitOr,
    ast.BitXor,
    ast.LShift,
    ast.RShift,
)
_SPEC_UNARY_OPS = (ast.UAdd, ast.USub, ast.Not, ast.Invert)
_SPEC_COMPARE_OPS = (
    ast.Eq,
    ast.NotEq,
    ast.Lt,
    ast.LtE,
    ast.Gt,
    ast.GtE,
    ast.Is,
    ast.IsNot,
    ast.In,
    ast.NotIn,
)


@dataclass(frozen=True, slots=True)
class TypeInfo:
    """Resolved v2 type expression with canonical text and class args."""

    canonical: str
    base: str
    args: tuple[TypeInfo, ...] = ()


@dataclass(frozen=True, slots=True)
class PureCall:
    """Static signature of a callable declared pure or predicate."""

    name: str
    min_args: int
    max_args: int | None = None
    returns_bool: bool = False


@dataclass(frozen=True, slots=True)
class SpecContext:
    """Names, types and callable declarations visible to one spec clause."""

    scope: dict[str, TypeInfo | None]
    classes: dict[str, dict[str, str]] = field(default_factory=dict)
    pure_calls: dict[str, PureCall] = field(default_factory=dict)
    return_type: TypeInfo | None = None
    allow_result: bool = False
    allow_old: bool = False


def _type_syntax_error(message: str, *, code: str = "PYPROVE-CONTRACT-TYPE") -> ContractSyntaxError:
    return ContractSyntaxError(message, code=code)


def _qualified_name(node: ast.expr) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _qualified_name(node.value)
        if parent is not None:
            return f"{parent}.{node.attr}"
    return None


def _normalize_type_name(raw: str) -> str:
    if raw in _TYPING_ALIASES:
        return _TYPING_ALIASES[raw]
    if raw.startswith("typing."):
        suffix = raw.split(".", 1)[1]
        return _TYPING_ALIASES.get(suffix, suffix)
    return raw


def _resolve_class_key(raw: str, classes: dict[str, dict[str, str]]) -> str | None:
    if raw in classes:
        return raw
    normalized = _normalize_type_name(raw)
    if normalized in classes:
        return normalized
    return None


def _subscript_arguments(node: ast.expr) -> list[ast.expr]:
    if isinstance(node, ast.Tuple):
        return list(node.elts)
    return [node]


def _parse_union_type(node: ast.BinOp, classes: dict[str, dict[str, str]]) -> TypeInfo:
    left = parse_type_node(node.left, classes=classes)
    right = parse_type_node(node.right, classes=classes)
    return TypeInfo(canonical=f"{left.canonical} | {right.canonical}", base="union", args=(left, right))


def _parse_union_subscript(raw: str, node: ast.Subscript, classes: dict[str, dict[str, str]]) -> TypeInfo:
    raw_args = _subscript_arguments(node.slice)
    if len(raw_args) < 2:  # noqa: PLR2004 - a union needs at least two members
        msg = "Union[...] needs at least two type arguments"
        raise _type_syntax_error(msg)
    parsed = tuple(parse_type_node(item, classes=classes) for item in raw_args)
    joined = ", ".join(item.canonical for item in parsed)
    return TypeInfo(canonical=f"{raw}[{joined}]", base="union", args=parsed)


def _parse_class_subscript(raw: str, node: ast.Subscript, classes: dict[str, dict[str, str]]) -> TypeInfo:
    class_key = _resolve_class_key(raw, classes)
    if class_key is None:
        msg = f"unknown type '{raw}'"
        raise _type_syntax_error(msg, code="PYPROVE-CONTRACT-UNKNOWN-TYPE")
    parsed_args = tuple(parse_type_node(item, classes=classes) for item in _subscript_arguments(node.slice))
    joined = ", ".join(item.canonical for item in parsed_args)
    return TypeInfo(canonical=f"{raw}[{joined}]", base=class_key, args=parsed_args)


def _parse_container_subscript(base: str, node: ast.Subscript, classes: dict[str, dict[str, str]]) -> TypeInfo:
    raw_args = _subscript_arguments(node.slice)
    low, high = _TYPE_ARITY[base]
    if (
        base == "tuple"
        and len(raw_args) == 2  # noqa: PLR2004 - variadic tuple is type plus Ellipsis
        and isinstance(raw_args[1], ast.Constant)
        and raw_args[1].value is Ellipsis
    ):
        element = parse_type_node(raw_args[0], classes=classes)
        return TypeInfo(canonical=f"tuple[{element.canonical}, ...]", base="tuple", args=(element,))
    if len(raw_args) < low or (high is not None and len(raw_args) > high):
        expected = str(low) if low == high else f"at least {low}"
        msg = f"{base}[...] needs {expected} type argument(s)"
        raise _type_syntax_error(msg)
    if any(isinstance(item, ast.Constant) for item in raw_args):
        msg = f"{base}[...] arguments must be types"
        raise _type_syntax_error(msg)
    parsed_args = tuple(parse_type_node(item, classes=classes) for item in raw_args)
    joined = ", ".join(item.canonical for item in parsed_args)
    return TypeInfo(canonical=f"{base}[{joined}]", base=base, args=parsed_args)


def _parse_subscript_type(node: ast.Subscript, classes: dict[str, dict[str, str]]) -> TypeInfo:
    raw = _qualified_name(node.value)
    if raw is None:
        msg = "type subscript must use a qualified type name"
        raise _type_syntax_error(msg)
    base = _normalize_type_name(raw)
    if base == "Union":
        return _parse_union_subscript(raw, node, classes)
    if base in _TYPE_ARITY:
        return _parse_container_subscript(base, node, classes)
    return _parse_class_subscript(raw, node, classes)


def _parse_named_type(node: ast.expr, classes: dict[str, dict[str, str]]) -> TypeInfo:
    raw = _qualified_name(node)
    if raw is None:
        msg = "unsupported type expression"
        raise _type_syntax_error(msg)
    if raw in _SCALAR_TYPE_NAMES:
        return TypeInfo(canonical=raw, base=raw)
    normalized = _normalize_type_name(raw)
    if normalized in _CONTAINER_TYPES:
        msg = f"type '{normalized}' requires type arguments"
        raise _type_syntax_error(msg)
    class_key = _resolve_class_key(raw, classes)
    if class_key is not None:
        return TypeInfo(canonical=raw, base=class_key)
    msg = f"unknown type '{raw}'"
    raise _type_syntax_error(msg, code="PYPROVE-CONTRACT-UNKNOWN-TYPE")


def parse_type_node(node: ast.expr, *, classes: dict[str, dict[str, str]]) -> TypeInfo:
    """Validate one v2 type annotation without importing user modules."""
    if isinstance(node, ast.Constant):
        if node.value is None:
            return TypeInfo(canonical="None", base="None")
        msg = "type expression must be a type name or subscripted type"
        raise _type_syntax_error(msg)
    if isinstance(node, ast.Name) and node.id == "None":
        return TypeInfo(canonical="None", base="None")
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
        return _parse_union_type(node, classes)
    if isinstance(node, ast.Subscript):
        return _parse_subscript_type(node, classes)
    return _parse_named_type(node, classes)


def parse_type_text(text: str, *, classes: dict[str, dict[str, str]]) -> TypeInfo:
    """Parse and validate a type annotation string."""
    try:
        tree = ast.parse(text.strip(), mode="eval")
    except SyntaxError as exc:
        msg = f"invalid type expression '{text}': {exc.msg}"
        raise _type_syntax_error(msg) from exc
    return parse_type_node(tree.body, classes=classes)


_TYPE_INT = TypeInfo(canonical="int", base="int")
_TYPE_FLOAT = TypeInfo(canonical="float", base="float")
_TYPE_BOOL = TypeInfo(canonical="bool", base="bool")
_TYPE_STR = TypeInfo(canonical="str", base="str")
_TYPE_NONE = TypeInfo(canonical="None", base="None")


class _SpecValidator:
    def __init__(self, context: SpecContext) -> None:
        self.context = context
        self.scope: dict[str, TypeInfo | None] = dict(context.scope)
        self.binders: set[str] = set()
        self.names: set[str] = set()
        self.uses_result = False
        self.uses_old = False
        self.uses_quantifiers = False
        self.uses_typed = False
        self.uses_type_domains = False
        self.features: set[str] = set()
        self.allow_range = False
        self.allow_result = context.allow_result
        self.allow_old = context.allow_old

    def _fail(self, message: str, *, code: str = "PYPROVE-CONTRACT-SYNTAX") -> Never:
        raise ContractSyntaxError(message, code=code)

    def _check_binder_name(self, name: str) -> None:
        if name in _RESERVED_SPEC_NAMES:
            msg = f"binder name '{name}' is reserved in v2 specifications"
            self._fail(msg, code="PYPROVE-CONTRACT-SHADOW")
        if name in self.scope or name in self.binders:
            msg = f"binder '{name}' shadows an outer name"
            self._fail(msg, code="PYPROVE-CONTRACT-SHADOW")

    def _bind(self, name: str, type_info: TypeInfo | None, body: ast.expr) -> TypeInfo | None:
        self._check_binder_name(name)
        self.scope[name] = type_info
        self.binders.add(name)
        try:
            return self.validate(body)
        finally:
            self.binders.remove(name)
            del self.scope[name]

    def _lambda_parts(self, node: ast.expr, helper: str) -> tuple[str, ast.expr]:
        if not isinstance(node, ast.Lambda):
            msg = f"{helper}(...) requires a lambda binder"
            self._fail(msg, code="PYPROVE-CONTRACT-LAMBDA")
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
            msg = f"{helper}(...) requires a lambda with exactly one plain binder"
            self._fail(msg, code="PYPROVE-CONTRACT-LAMBDA")
        return args.args[0].arg, node.body

    def _call_arguments(self, node: ast.Call) -> tuple[str, list[ast.expr]]:
        if node.keywords:
            msg = "keyword arguments are not allowed in specifications"
            self._fail(msg, code="PYPROVE-CONTRACT-CALL")
        if any(isinstance(arg, ast.Starred) for arg in node.args):
            msg = "starred arguments are not allowed in specifications"
            self._fail(msg, code="PYPROVE-CONTRACT-CALL")
        if not isinstance(node.func, ast.Name):
            msg = "only direct helper or pure function calls are allowed in specifications"
            self._fail(msg, code="PYPROVE-CONTRACT-CALL")
        return node.func.id, list(node.args)

    def _arity(self, name: str, args: list[ast.expr], count: int) -> None:
        if len(args) != count:
            msg = f"'{name}' takes exactly {count} argument(s)"
            self._fail(msg, code="PYPROVE-CONTRACT-CALL")

    def _validate_result_call(self, args: list[ast.expr]) -> TypeInfo | None:
        if not self.allow_result:
            msg = "'result()' is only allowed in an ensures clause"
            self._fail(msg, code="PYPROVE-CONTRACT-RESULT")
        if len(args) > 1:
            msg = "'result' takes zero or one type argument"
            self._fail(msg, code="PYPROVE-CONTRACT-CALL")
        result_type = self.context.return_type
        if args:
            result_type = parse_type_node(args[0], classes=self.context.classes)
        self.uses_result = True
        self.features.add("result")
        return result_type

    def _validate_old_call(self, args: list[ast.expr]) -> TypeInfo | None:
        if not self.allow_old:
            msg = "'old(...)' is only allowed in an ensures clause"
            self._fail(msg, code="PYPROVE-CONTRACT-OLD")
        self._arity("old", args, 1)
        old_allow_result = self.allow_result
        old_allow_old = self.allow_old
        self.allow_result = False
        self.allow_old = False
        try:
            value_type = self.validate(args[0])
        finally:
            self.allow_result = old_allow_result
            self.allow_old = old_allow_old
        self.uses_old = True
        self.features.add("old")
        return value_type

    def _validate_typed_call(self, args: list[ast.expr]) -> TypeInfo | None:
        self._arity("typed", args, 2)
        self.validate(args[0])
        type_info = parse_type_node(args[1], classes=self.context.classes)
        self.uses_typed = True
        self.features.add("typed_literals")
        return type_info

    def _validate_let_call(self, args: list[ast.expr]) -> TypeInfo | None:
        self._arity("let", args, 3)
        self.validate(args[0])
        type_info = parse_type_node(args[1], classes=self.context.classes)
        binder, body = self._lambda_parts(args[2], "let")
        self.features.add("let")
        return self._bind(binder, type_info, body)

    def _domain_is_type(self, node: ast.expr) -> bool:  # noqa: PLR0911 - type-domain heuristic
        if isinstance(node, ast.Constant):
            return node.value is None
        if isinstance(node, ast.Name):
            return node.id not in self.scope
        if isinstance(node, ast.Attribute):
            raw = _qualified_name(node)
            if raw is None:
                return False
            return raw.split(".", 1)[0] not in self.scope
        if isinstance(node, ast.Subscript):
            return self._domain_is_type(node.value)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return self._domain_is_type(node.left) and self._domain_is_type(node.right)
        return False

    def _validate_quantifier_call(self, name: str, args: list[ast.expr]) -> TypeInfo | None:
        self._arity(name, args, 2)
        domain = args[0]
        binder_type: TypeInfo | None = None
        if self._domain_is_type(domain):
            binder_type = parse_type_node(domain, classes=self.context.classes)
            self.uses_type_domains = True
            self.features.add("type_domain_quantifiers")
        else:
            old_range = self.allow_range
            self.allow_range = True
            try:
                self.validate(domain)
            finally:
                self.allow_range = old_range
        binder, body = self._lambda_parts(args[1], name)
        self.uses_quantifiers = True
        self.features.add("quantifiers")
        self._bind(binder, binder_type, body)
        return _TYPE_BOOL

    def _validate_connective_call(self, args: list[ast.expr]) -> TypeInfo | None:
        self._arity("implies/iff", args, 2)
        self.validate(args[0])
        self.validate(args[1])
        self.features.add("connectives")
        return _TYPE_BOOL

    def _validate_safe_call(self, name: str, args: list[ast.expr]) -> TypeInfo | None:
        if name == "range" and not self.allow_range:
            msg = "'range(...)' is only allowed as a finite quantifier domain"
            self._fail(msg, code="PYPROVE-CONTRACT-CALL")
        if name in {"abs", "len"}:
            self._arity(name, args, 1)
        elif name == "range":
            if not 1 <= len(args) <= 3:  # noqa: PLR2004 - Python range arity
                msg = "'range' takes one to three arguments"
                self._fail(msg, code="PYPROVE-CONTRACT-CALL")
        elif not args:
            msg = f"'{name}' needs at least one argument"
            self._fail(msg, code="PYPROVE-CONTRACT-CALL")
        for arg in args:
            self.validate(arg)
        if name in {"abs", "len"}:
            return _TYPE_INT
        return None

    def _validate_pure_call(self, name: str, args: list[ast.expr]) -> TypeInfo | None:
        pure = self.context.pure_calls.get(name)
        if pure is None:
            msg = f"unsupported call '{name}' in specification"
            self._fail(msg, code="PYPROVE-CONTRACT-CALL")
        if len(args) < pure.min_args or (pure.max_args is not None and len(args) > pure.max_args):
            msg = f"pure call '{name}' received an invalid argument count"
            self._fail(msg, code="PYPROVE-CONTRACT-CALL")
        for arg in args:
            self.validate(arg)
        self.features.add("pure_calls")
        return _TYPE_BOOL if pure.returns_bool else None

    def _validate_named_call(self, name: str, args: list[ast.expr]) -> TypeInfo | None:
        if name in _SAFE_SPEC_CALLS or name == "range":
            return self._validate_safe_call(name, args)
        return self._validate_pure_call(name, args)

    def _validate_call(self, node: ast.Call) -> TypeInfo | None:
        name, args = self._call_arguments(node)
        if name == "forall":
            return self._validate_quantifier_call(name, args)
        if name == "exists":
            return self._validate_quantifier_call(name, args)
        handlers = {
            "result": self._validate_result_call,
            "old": self._validate_old_call,
            "typed": self._validate_typed_call,
            "let": self._validate_let_call,
            "implies": self._validate_connective_call,
            "iff": self._validate_connective_call,
        }
        handler = handlers.get(name)
        if handler is not None:
            return handler(args)
        return self._validate_named_call(name, args)

    def _validate_constant(self, node: ast.Constant) -> TypeInfo | None:
        value = node.value
        if value is None:
            return _TYPE_NONE
        if isinstance(value, bool):
            return _TYPE_BOOL
        if isinstance(value, int):
            return _TYPE_INT
        if isinstance(value, float):
            return _TYPE_FLOAT
        if isinstance(value, str):
            return _TYPE_STR
        msg = f"unsupported literal type {type(value).__name__}"
        self._fail(msg, code="PYPROVE-CONTRACT-LITERAL")
        return None

    def _validate_name(self, node: ast.Name) -> TypeInfo | None:
        if not isinstance(node.ctx, ast.Load):
            msg = "only value references are allowed in specifications"
            self._fail(msg)
        if node.id == "result":
            msg = "use result() or result(Type) instead of bare result"
            self._fail(msg, code="PYPROVE-CONTRACT-RESULT")
        if node.id == "old":
            msg = "'old' may only be called as old(EXPR)"
            self._fail(msg, code="PYPROVE-CONTRACT-OLD")
        if node.id not in self.scope:
            msg = f"unknown name '{node.id}' in specification"
            self._fail(msg, code="PYPROVE-CONTRACT-UNKNOWN-NAME")
        if node.id not in self.binders:
            self.names.add(node.id)
        return self.scope[node.id]

    def _validate_sequence(self, node: ast.List | ast.Tuple | ast.Set) -> TypeInfo | None:
        for element in node.elts:
            if isinstance(element, ast.Starred):
                msg = "starred literals are not allowed in specifications"
                self._fail(msg, code="PYPROVE-CONTRACT-UNSUPPORTED")
            self.validate(element)
        return None

    def _validate_dict(self, node: ast.Dict) -> TypeInfo | None:
        for key, value in zip(node.keys, node.values, strict=True):
            if key is None:
                msg = "dictionary unpacking is not allowed in specifications"
                self._fail(msg, code="PYPROVE-CONTRACT-UNSUPPORTED")
            self.validate(key)
            self.validate(value)
        return None

    def _validate_unary(self, node: ast.UnaryOp) -> TypeInfo | None:
        if not isinstance(node.op, _SPEC_UNARY_OPS):
            msg = f"unsupported unary operator {type(node.op).__name__}"
            self._fail(msg, code="PYPROVE-CONTRACT-OPERATOR")
        self.validate(node.operand)
        return _TYPE_BOOL if isinstance(node.op, ast.Not) else None

    def _validate_binary(self, node: ast.BinOp) -> TypeInfo | None:
        if not isinstance(node.op, _SPEC_BIN_OPS):
            msg = f"unsupported binary operator {type(node.op).__name__}"
            self._fail(msg, code="PYPROVE-CONTRACT-OPERATOR")
        self.validate(node.left)
        self.validate(node.right)
        return None

    def _validate_boolop(self, node: ast.BoolOp) -> TypeInfo | None:
        if not isinstance(node.op, (ast.And, ast.Or)):
            msg = "unsupported boolean operator"
            self._fail(msg, code="PYPROVE-CONTRACT-OPERATOR")
        for value in node.values:
            self.validate(value)
        return _TYPE_BOOL

    def _validate_compare(self, node: ast.Compare) -> TypeInfo | None:
        if any(not isinstance(op, _SPEC_COMPARE_OPS) for op in node.ops):
            msg = "unsupported comparison operator"
            self._fail(msg, code="PYPROVE-CONTRACT-OPERATOR")
        self.validate(node.left)
        for comparator in node.comparators:
            self.validate(comparator)
        return _TYPE_BOOL

    def _validate_attribute(self, node: ast.Attribute) -> TypeInfo | None:
        base_type = self.validate(node.value)
        classes = self.context.classes
        if base_type is None or base_type.base not in classes:
            msg = f"attribute '{node.attr}' requires a resolved struct or class type"
            self._fail(msg, code="PYPROVE-CONTRACT-ATTRIBUTE")
        fields = classes[base_type.base]
        if node.attr not in fields:
            msg = f"unknown field '{node.attr}' on type '{base_type.canonical}'"
            self._fail(msg, code="PYPROVE-CONTRACT-UNKNOWN-FIELD")
        field_type = parse_type_text(fields[node.attr], classes=classes)
        self.features.add("field_access")
        return field_type

    def _validate_slice(self, node: ast.expr) -> None:
        if isinstance(node, ast.Slice):
            for part in (node.lower, node.upper, node.step):
                if part is not None:
                    self.validate(part)
            return
        if isinstance(node, ast.Tuple):
            for element in node.elts:
                self._validate_slice(element)
            return
        self.validate(node)

    def _subscript_result_type(self, base_type: TypeInfo | None, slice_node: ast.expr) -> TypeInfo | None:
        if base_type is None:
            return None
        if base_type.base == "list" and base_type.args:
            return base_type.args[0]
        if base_type.base == "dict" and len(base_type.args) == 2:  # noqa: PLR2004 - dict key and value
            return base_type.args[1]
        if (
            base_type.base == "tuple"
            and isinstance(slice_node, ast.Constant)
            and type(slice_node.value) is int
            and 0 <= slice_node.value < len(base_type.args)
        ):
            return base_type.args[slice_node.value]
        return None

    def _validate_subscript(self, node: ast.Subscript) -> TypeInfo | None:
        base_type = self.validate(node.value)
        self._validate_slice(node.slice)
        return self._subscript_result_type(base_type, node.slice)

    def validate(self, node: ast.expr) -> TypeInfo | None:  # noqa: C901, PLR0911 - explicit expression node dispatch
        if isinstance(node, ast.Constant):
            return self._validate_constant(node)
        if isinstance(node, ast.Name):
            return self._validate_name(node)
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            return self._validate_sequence(node)
        if isinstance(node, ast.Dict):
            return self._validate_dict(node)
        if isinstance(node, ast.UnaryOp):
            return self._validate_unary(node)
        if isinstance(node, ast.BinOp):
            return self._validate_binary(node)
        if isinstance(node, ast.BoolOp):
            return self._validate_boolop(node)
        if isinstance(node, ast.Compare):
            return self._validate_compare(node)
        if isinstance(node, ast.Call):
            return self._validate_call(node)
        if isinstance(node, ast.Attribute):
            return self._validate_attribute(node)
        if isinstance(node, ast.Subscript):
            return self._validate_subscript(node)
        if isinstance(node, ast.Lambda):
            msg = "lambda expressions are only allowed as helper binders"
            self._fail(msg, code="PYPROVE-CONTRACT-LAMBDA")
        msg = f"unsupported specification construct {type(node).__name__}"
        self._fail(msg, code="PYPROVE-CONTRACT-UNSUPPORTED")
        return None


def parse_spec_expression(node: ast.expr, *, context: SpecContext) -> ParsedExpression:
    """Validate and canonicalize one v2 specification expression AST."""
    validator = _SpecValidator(context)
    validator.validate(node)
    canonical = ast.unparse(node)
    return ParsedExpression(
        source=canonical,
        canonical=canonical,
        names=frozenset(validator.names),
        uses_result=validator.uses_result,
        uses_old=validator.uses_old,
        uses_quantifiers=validator.uses_quantifiers,
        uses_typed=validator.uses_typed,
        uses_type_domains=validator.uses_type_domains,
        features=frozenset(validator.features),
    )


_MEASURE_FORBIDDEN_CALLS = frozenset({"forall", "exists", "implies", "iff", "let", "old", "result", "typed"})


def _check_measure_node(node: ast.expr) -> None:
    if isinstance(node, ast.Tuple):
        if not node.elts:
            msg = "variant tuple must not be empty"
            raise ContractSyntaxError(msg, code="PYPROVE-CONTRACT-MEASURE")
        for element in node.elts:
            _check_measure_node(element)
        return
    for child in ast.walk(node):
        if isinstance(child, (ast.BoolOp, ast.Compare)):
            msg = "variant must be an integer expression or tuple, not a boolean formula"
            raise ContractSyntaxError(msg, code="PYPROVE-CONTRACT-MEASURE")
        if isinstance(child, ast.UnaryOp) and isinstance(child.op, ast.Not):
            msg = "variant must not contain boolean negation"
            raise ContractSyntaxError(msg, code="PYPROVE-CONTRACT-MEASURE")
        if isinstance(child, ast.Constant) and isinstance(child.value, (bool, float, str, bytes, type(None))):
            msg = "variant measures must use integer expressions"
            raise ContractSyntaxError(msg, code="PYPROVE-CONTRACT-MEASURE")
        if (
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Name)
            and child.func.id in _MEASURE_FORBIDDEN_CALLS
        ):
            msg = "variant must not contain quantifiers or boolean helpers"
            raise ContractSyntaxError(msg, code="PYPROVE-CONTRACT-MEASURE")


def parse_measure_expression(node: ast.expr, *, context: SpecContext) -> ParsedExpression:
    """Validate one v2 loop or recursion termination measure."""
    validator = _SpecValidator(context)
    validator.allow_result = False
    validator.allow_old = False
    validator.validate(node)
    _check_measure_node(node)
    canonical = ast.unparse(node)
    features = set(validator.features)
    features.add("variant_measure")
    return ParsedExpression(
        source=canonical,
        canonical=canonical,
        names=frozenset(validator.names),
        uses_result=False,
        uses_old=False,
        uses_quantifiers=False,
        uses_typed=validator.uses_typed,
        uses_type_domains=False,
        features=frozenset(features),
    )
