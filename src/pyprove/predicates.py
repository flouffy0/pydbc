"""Generate standalone predicate modules for extracted contracts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pyprove.manifest import Manifest
    from pyprove.models import ContractRecord, FunctionRecord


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
        pieces.append(f"result: {function.return_type or 'object'}")
    return ", ".join(pieces)


def generate_predicate_module(function: FunctionRecord) -> GeneratedPredicate:
    """Generate predicate functions for one contracted function."""
    safe = _safe_name(function.item_path)
    lines = ["from __future__ import annotations", "", ""]
    lines += ["def old[T](value: T) -> T:", "    return value", "", ""]
    for contract in function.contracts:
        ensures = contract.kind == "ensures"
        name = f"_pyprove_{safe}_{contract.kind}_{contract.ordinal}"
        lines.append(f"def {name}({_signature(function, ensures=ensures)}) -> bool:")
        lines.append(f"    return {contract.canonical}")
        lines.append("")
    return GeneratedPredicate(filename=f"{safe}.py", source="\n".join(lines))


def generate_for_manifest(manifest: Manifest) -> tuple[GeneratedPredicate, ...]:
    """Generate predicate modules for all supported contracted functions."""
    return tuple(
        generate_predicate_module(function)
        for function in manifest.functions
        if function.supported and function.has_contracts
    )


def contract_predicate_name(function: FunctionRecord, contract: ContractRecord) -> str:
    """Return the generated predicate name for a contract clause."""
    return f"_pyprove_{_safe_name(function.item_path)}_{contract.kind}_{contract.ordinal}"
