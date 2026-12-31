from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyprove.diagnostics import Diagnostic
from pyprove.errors import ConfigError
from pyprove.models import ContractRecord, FunctionRecord, Param

APPROVALS_SCHEMA = "pyprove.approvals.v1"


@dataclass(frozen=True, slots=True)
class Change:
    kind: str
    function_id: str
    clause_kind: str | None
    old: str | None
    new: str | None
    weakening: bool


def _clauses(function: FunctionRecord) -> dict[tuple[str, int], ContractRecord]:
    return {(contract.kind, contract.ordinal): contract for contract in function.contracts}


def diff_functions(old: FunctionRecord, new: FunctionRecord) -> list[Change]:
    changes: list[Change] = []
    old_clauses = _clauses(old)
    new_clauses = _clauses(new)
    for key in sorted(set(old_clauses) | set(new_clauses)):
        kind, _ordinal = key
        old_clause = old_clauses.get(key)
        new_clause = new_clauses.get(key)
        if old_clause is None and new_clause is not None:
            weakening = kind == "ensures"
            changes.append(Change(f"{kind}_added", old.item_path, kind, None, new_clause.canonical, weakening))
        elif old_clause is not None and new_clause is None:
            weakening = kind == "requires"
            changes.append(Change(f"{kind}_removed", old.item_path, kind, old_clause.canonical, None, weakening))
        elif old_clause is not None and new_clause is not None and old_clause.canonical != new_clause.canonical:
            changes.append(
                Change(
                    f"{kind}_changed",
                    old.item_path,
                    kind,
                    old_clause.canonical,
                    new_clause.canonical,
                    True,
                )
            )
    return changes


def diff_manifests(
    old_functions: tuple[FunctionRecord, ...] | list[FunctionRecord],
    new_functions: tuple[FunctionRecord, ...] | list[FunctionRecord],
) -> tuple[Change, ...]:
    old_map = {function.item_path: function for function in old_functions}
    new_map = {function.item_path: function for function in new_functions}
    changes: list[Change] = []
    for item_path in sorted(set(old_map) | set(new_map)):
        old = old_map.get(item_path)
        new = new_map.get(item_path)
        if old is None and new is not None:
            if new.has_contracts:
                changes.append(Change("function_added", item_path, None, None, None, False))
        elif old is not None and new is None:
            if old.has_contracts:
                changes.append(Change("function_removed", item_path, None, None, None, True))
        elif old is not None and new is not None:
            changes.extend(diff_functions(old, new))
    return tuple(changes)


def load_manifest_functions(path: str | Path) -> tuple[FunctionRecord, ...]:
    target = Path(path)
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"cannot read manifest {target}: {exc}", code="PYPROVE-DIFF-001") from exc
    if (
        not isinstance(raw, dict)
        or raw.get("schema") != "pyprove.manifest.v1"
        or not isinstance(raw.get("functions"), list)
    ):
        raise ConfigError("manifest must be pyprove.manifest.v1 with functions", code="PYPROVE-DIFF-001")
    functions: list[FunctionRecord] = []
    for item in raw["functions"]:
        if not isinstance(item, dict):
            raise ConfigError("manifest function entry must be an object", code="PYPROVE-DIFF-001")
        contracts_raw = item.get("contracts", [])
        contracts: list[ContractRecord] = []
        for contract_raw in contracts_raw:
            if not isinstance(contract_raw, dict):
                raise ConfigError("manifest contract entry must be an object", code="PYPROVE-DIFF-001")
            source = contract_raw.get("source", {})
            contracts.append(
                ContractRecord(
                    kind=str(contract_raw["kind"]),
                    ordinal=int(contract_raw["ordinal"]),
                    expression=str(contract_raw.get("predicate", "")),
                    canonical=str(contract_raw["canonical"]),
                    digest=str(contract_raw["digest"]),
                    file=str(source.get("file", item.get("path", ""))),
                    line=int(source.get("line", 0)),
                    column=int(source.get("column", 0)),
                )
            )
        signature = item.get("signature", {})
        params = tuple(
            Param(name=str(param["name"]), ty=str(param["ty"]))
            for param in signature.get("params", [])
            if isinstance(param, dict)
        )
        functions.append(
            FunctionRecord(
                module=str(item.get("module", "")),
                name=str(item.get("name", "")),
                qualname=str(item.get("qualname", "")),
                path=str(item.get("path", "")),
                line=int(item.get("line", 0)),
                column=int(item.get("column", 0)),
                params=params,
                return_type=signature.get("return_type"),
                contracts=tuple(contracts),
                implementation_digest=str(item.get("implementation_digest", "")),
                supported=bool(item.get("supported", True)),
                unsupported_reason=item.get("unsupported_reason"),
                eligible=bool(item.get("eligible", True)),
            )
        )
    return tuple(functions)


def parse_approvals(raw: Any) -> set[str]:
    if not isinstance(raw, dict) or raw.get("schema") != APPROVALS_SCHEMA:
        raise ConfigError(f"approvals must have schema {APPROVALS_SCHEMA}", code="PYPROVE-DIFF-002")
    entries = raw.get("approvals")
    if not isinstance(entries, list):
        raise ConfigError("approvals must contain a list", code="PYPROVE-DIFF-002")
    approved: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ConfigError("approval entry must be an object", code="PYPROVE-DIFF-002")
        for required in ("owner", "reason"):
            if not isinstance(entry.get(required), str) or not entry[required].strip():
                raise ConfigError(f"approval entry needs non-empty {required}", code="PYPROVE-DIFF-002")
        for key in ("function_id", "obligation_id"):
            if isinstance(entry.get(key), str):
                approved.add(entry[key])
    return approved


def weakening_diagnostics(changes: tuple[Change, ...] | list[Change], approved: set[str]) -> tuple[Diagnostic, ...]:
    diagnostics: list[Diagnostic] = []
    for change in changes:
        if not change.weakening or change.function_id in approved:
            continue
        diagnostics.append(
            Diagnostic(
                code="PYPROVE-CONTRACT-WEAKENED",
                message=f"{change.function_id}: {change.kind} ({change.old!r} -> {change.new!r}) is a weakening and needs approval",
                severity="error",
                function_id=change.function_id,
            )
        )
    return tuple(sorted(diagnostics, key=lambda diagnostic: diagnostic.sort_key()))
