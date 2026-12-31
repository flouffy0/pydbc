"""Opt-in runtime contract checks. Never used by the decorators automatically."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from pydbc.contracts import get_contracts


class ContractViolation(AssertionError):
    """Raised when an opt-in runtime contract check fails."""


def check_contracts[F: Callable[..., Any]](func: F, *args: Any, **kwargs: Any) -> Any:
    """Evaluate attached contract strings for one call and return the result."""
    bundle = get_contracts(func)
    if not bundle.clauses:
        return func(*args, **kwargs)
    namespace = dict(getattr(func, "__globals__", {}))
    code = getattr(func, "__code__", None)
    if code is not None:
        namespace.update(dict(zip(code.co_varnames, args, strict=False)))
    namespace.update(kwargs)
    name = getattr(func, "__name__", repr(func))
    for clause in bundle.clauses:
        if clause.kind == "requires" and not bool(eval(clause.expression, {"__builtins__": {}}, namespace)):  # noqa: S307
            raise ContractViolation(f"requires({clause.expression}) violated for {name}")
    result = func(*args, **kwargs)
    namespace["result"] = result
    for clause in bundle.clauses:
        if clause.kind == "ensures" and not bool(eval(clause.expression, {"__builtins__": {}}, namespace)):  # noqa: S307
            raise ContractViolation(f"ensures({clause.expression}) violated for {name}")
    return result
