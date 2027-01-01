"""Runtime contract metadata only; no proof work happens here."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

CONTRACT_ATTR = "__pyprove__"
type ClauseKind = Literal["requires", "ensures"]


@dataclass(frozen=True, slots=True)
class ContractClause:
    """One attached requires or ensures clause string."""

    kind: ClauseKind
    expression: str
    ordinal: int


@dataclass(frozen=True, slots=True)
class ContractBundle:
    """Ordered collection of contract clauses attached to a callable."""

    clauses: tuple[ContractClause, ...]


def _validate_expression(kind: ClauseKind, expression: str) -> None:
    if not isinstance(expression, str):
        msg = f"{kind} contract must be a string, got {type(expression).__name__}"
        raise TypeError(msg)
    if not expression.strip():
        msg = f"{kind} contract must not be empty"
        raise ValueError(msg)


def _record[F: Callable[..., Any]](func: F, kind: ClauseKind, expression: str) -> F:
    _validate_expression(kind, expression)
    existing = getattr(func, CONTRACT_ATTR, None)
    bundle = existing if isinstance(existing, ContractBundle) else ContractBundle(())
    clauses = list(bundle.clauses)
    ordinal = sum(1 for clause in clauses if clause.kind == kind)
    clauses.append(ContractClause(kind=kind, expression=expression, ordinal=ordinal))
    setattr(func, CONTRACT_ATTR, ContractBundle(tuple(clauses)))
    return func


def requires[F: Callable[..., Any]](expression: str) -> Callable[[F], F]:
    """Attach a precondition string without evaluating it."""
    _validate_expression("requires", expression)

    def decorate(func: F) -> F:
        """Attach the validated requires expression to the decorated function."""
        return _record(func, "requires", expression)

    return decorate


def ensures[F: Callable[..., Any]](expression: str) -> Callable[[F], F]:
    """Attach a postcondition string without evaluating it."""
    _validate_expression("ensures", expression)

    def decorate(func: F) -> F:
        """Attach the validated ensures expression to the decorated function."""
        return _record(func, "ensures", expression)

    return decorate


def get_contracts(func: object) -> ContractBundle:
    """Return attached contracts in decorator application order."""
    bundle = getattr(func, CONTRACT_ATTR, None)
    if isinstance(bundle, ContractBundle):
        return bundle
    return ContractBundle(())


__all__ = ["CONTRACT_ATTR", "ContractBundle", "ContractClause", "ensures", "get_contracts", "requires"]
