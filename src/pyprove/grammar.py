"""Safe contract expression grammar validation and canonicalization."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import TYPE_CHECKING, override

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
