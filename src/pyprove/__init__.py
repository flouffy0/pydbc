"""pyprove runtime contract surface and public version."""

from __future__ import annotations

from pyprove.contracts import CONTRACT_ATTR, ContractBundle, ContractClause, ensures, get_contracts, requires
from pyprove.spec import (
    PYPROVE_TARGET_ATTR,
    PyproveTarget,
    SpecificationUsageError,
    exists,
    forall,
    get_pyprove_target,
    iff,
    implies,
    invariant,
    let,
    old,
    pyprove,
    result,
    typed,
    variant,
)

__version__ = "0.3.0"
__all__ = [
    "CONTRACT_ATTR",
    "PYPROVE_TARGET_ATTR",
    "ContractBundle",
    "ContractClause",
    "PyproveTarget",
    "SpecificationUsageError",
    "ensures",
    "exists",
    "forall",
    "get_contracts",
    "get_pyprove_target",
    "iff",
    "implies",
    "invariant",
    "let",
    "old",
    "pyprove",
    "requires",
    "result",
    "typed",
    "variant",
]
