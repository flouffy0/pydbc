from __future__ import annotations

import ast
from collections.abc import Iterable
from dataclasses import dataclass

from pyprove.errors import ContractError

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
    def __init__(self, message: str, *, code: str = "PYPROVE-CONTRACT-SYNTAX") -> None:
        super().__init__(message, code=code)


@dataclass(frozen=True, slots=True)
class ParsedExpression:
    source: str
    canonical: str
    names: frozenset[str]
    uses_result: bool
    uses_old: bool


def _fail(message: str, *, code: str = "PYPROVE-CONTRACT-SYNTAX") -> ContractSyntaxError:
    return ContractSyntaxError(message, code=code)


class _Validator(ast.NodeVisitor):
    def __init__(self, params: frozenset[str], *, allow_result: bool, allow_old: bool) -> None:
        self.params = params
        self.allow_result = allow_result
        self.allow_old = allow_old
        self.names: set[str] = set()
        self.uses_result = False
        self.uses_old = False

    def visit_Expression(self, node: ast.Expression) -> None:
        self.visit(node.body)

    def visit_Constant(self, node: ast.Constant) -> None:
        if not isinstance(node.value, (bool, int, float, str, type(None))):
            raise _fail(f"unsupported literal type {type(node.value).__name__}", code="PYPROVE-CONTRACT-LITERAL")

    def visit_Name(self, node: ast.Name) -> None:
        if not isinstance(node.ctx, ast.Load):
            raise _fail("only value references are allowed in contracts")
        if node.id == "result":
            if not self.allow_result:
                raise _fail("'result' is only allowed in an ensures clause", code="PYPROVE-CONTRACT-RESULT")
            self.uses_result = True
        elif node.id in _RESERVED:
            raise _fail(f"'{node.id}' may only be called as a contract helper", code="PYPROVE-CONTRACT-NAME")
        elif node.id not in self.params:
            raise _fail(f"unknown name '{node.id}' in contract", code="PYPROVE-CONTRACT-UNKNOWN-NAME")
        self.names.add(node.id)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
        if not isinstance(node.op, _PORTABLE_UNARY):
            raise _fail(f"unsupported unary operator {type(node.op).__name__}", code="PYPROVE-CONTRACT-OPERATOR")
        self.visit(node.operand)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        if not isinstance(node.op, _PORTABLE_BINOPS):
            raise _fail(f"unsupported binary operator {type(node.op).__name__}", code="PYPROVE-CONTRACT-OPERATOR")
        self.visit(node.left)
        self.visit(node.right)

    def visit_BoolOp(self, node: ast.BoolOp) -> None:
        if not isinstance(node.op, (ast.And, ast.Or)):
            raise _fail("unsupported boolean operator", code="PYPROVE-CONTRACT-OPERATOR")
        for value in node.values:
            self.visit(value)

    def visit_Compare(self, node: ast.Compare) -> None:
        if any(not isinstance(op, _PORTABLE_CMP) for op in node.ops):
            raise _fail("unsupported comparison operator", code="PYPROVE-CONTRACT-OPERATOR")
        self.visit(node.left)
        for comparator in node.comparators:
            self.visit(comparator)

    def visit_Call(self, node: ast.Call) -> None:
        if node.keywords:
            raise _fail("keyword arguments are not allowed in contracts", code="PYPROVE-CONTRACT-CALL")
        if any(isinstance(arg, ast.Starred) for arg in node.args):
            raise _fail("starred arguments are not allowed in contracts", code="PYPROVE-CONTRACT-CALL")
        if not isinstance(node.func, ast.Name):
            raise _fail("only direct calls to contract helpers are allowed", code="PYPROVE-CONTRACT-CALL")
        name = node.func.id
        if name == "old":
            if not self.allow_old:
                raise _fail("'old(...)' is only allowed in an ensures clause", code="PYPROVE-CONTRACT-OLD")
            if len(node.args) != 1 or not isinstance(node.args[0], ast.Name) or node.args[0].id not in self.params:
                raise _fail("'old(...)' takes one parameter name", code="PYPROVE-CONTRACT-OLD")
            self.uses_old = True
            self.names.add(node.args[0].id)
            return
        if name not in _PURE_CALLS:
            raise _fail(f"unsupported call '{name}' in contract", code="PYPROVE-CONTRACT-CALL")
        if len(node.args) < 1:
            raise _fail(f"'{name}' needs at least one argument", code="PYPROVE-CONTRACT-CALL")
        for arg in node.args:
            self.visit(arg)

    def generic_visit(self, node: ast.AST) -> None:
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
            raise _fail(f"unsupported expression construct {type(node).__name__}", code="PYPROVE-CONTRACT-UNSUPPORTED")
        super().generic_visit(node)


def parse_expression(
    expression: str,
    *,
    params: Iterable[str] = (),
    allow_result: bool = False,
    allow_old: bool = False,
) -> ParsedExpression:
    if not isinstance(expression, str) or not expression.strip():
        raise _fail("contract expression must be a non-empty string", code="PYPROVE-CONTRACT-EMPTY")
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError as exc:
        raise ContractSyntaxError(f"invalid contract expression: {exc.msg}", code="PYPROVE-CONTRACT-SYNTAX") from exc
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
        raise ContractSyntaxError(f"invalid contract expression: {exc.msg}", code="PYPROVE-CONTRACT-SYNTAX") from exc


def is_literal_boolean(expression: str, value: bool) -> bool:
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError:
        return False
    return isinstance(tree.body, ast.Constant) and tree.body.value is value
