"""Runtime contract literal helpers and v2 clause metadata."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from collections.abc import Callable

CONTRACT_ATTR = "__pyprove__"
type ClauseKind = Literal["requires", "ensures", "invariant", "variant", "class_invariant"]


@dataclass(frozen=True, slots=True)
class ContractClause:
    """One extracted v2 clause used by opt-in runtime checking."""

    kind: ClauseKind
    expression: str
    ordinal: int
    loop: int | None = None


@dataclass(frozen=True, slots=True)
class ContractBundle:
    """Ordered collection of extracted v2 clauses for a callable."""

    clauses: tuple[ContractClause, ...]


def _reject_legacy_string(name: str, value: object) -> None:
    if isinstance(value, str):
        msg = f"{name}(...) requires a lazy lambda in v2; v0.1 string contracts are not supported"
        raise TypeError(msg)


def requires(predicate: Callable[[], object], /) -> None:
    """Accept a deferred v2 precondition lambda without evaluating it."""
    _reject_legacy_string("requires", predicate)
    if not callable(predicate):
        msg = "requires(...) requires a lazy lambda argument"
        raise TypeError(msg)


def ensures(predicate: Callable[[], object], /) -> None:
    """Accept a deferred v2 postcondition lambda without evaluating it."""
    _reject_legacy_string("ensures", predicate)
    if not callable(predicate):
        msg = "ensures(...) requires a lazy lambda argument"
        raise TypeError(msg)


def get_contracts(func: object) -> ContractBundle:
    """Extract v2 clauses from a callable's source AST without evaluating them."""
    from pyprove.runtime import extract_contract_bundle  # noqa: PLC0415 - avoid runtime module cycle

    return extract_contract_bundle(func)


__all__ = ["CONTRACT_ATTR", "ContractBundle", "ContractClause", "ensures", "get_contracts", "requires"]
