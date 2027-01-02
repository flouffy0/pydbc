"""Statuses, guarantee scopes, evidence and gate evaluation."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from pyprove.diagnostics import Diagnostic


class Status(StrEnum):
    """Supported verification status tokens."""

    PROVED = "proved"
    BOUNDED_PROVED = "bounded_proved"
    RUNTIME_ONLY = "runtime_only"
    TRUSTED = "trusted"
    UNCONTRACTED = "uncontracted"
    FAILED = "failed"
    UNKNOWN = "unknown"
    UNSUPPORTED = "unsupported"
    ERROR = "error"
    NO_COUNTEREXAMPLE = "no_counterexample"


ALL_STATUSES: tuple[Status, ...] = tuple(Status)
_STATUS_BY_VALUE = {status.value: status for status in Status}


def parse_status(value: str) -> Status:
    """Parse a status token or raise ValueError."""
    try:
        return _STATUS_BY_VALUE[value]
    except KeyError as exc:
        msg = f"unknown status token: {value!r}"
        raise ValueError(msg) from exc


@dataclass(frozen=True, slots=True)
class GuaranteeScope:
    """Declared guarantee scope of a backend verdict."""

    termination: str = "unknown"
    exceptions: str = "unknown"
    integers: str = "unknown"
    floats: str = "unknown"
    aliasing: str = "unknown"
    mutation: str = "unknown"
    environment: str = "unknown"
    python_version: str = "unknown"
    platform: str = "unknown"

    @classmethod
    def from_dict(cls, value: dict[str, Any] | None) -> GuaranteeScope | None:
        """Parse and validate a guarantee scope mapping."""
        if value is None:
            return None
        fields: dict[str, str] = {}
        for name in cls.__dataclass_fields__:
            raw = value.get(name, "unknown")
            if not isinstance(raw, str) or not raw:
                return None
            fields[name] = raw
        return cls(**fields)

    def to_dict(self) -> dict[str, str]:
        """Return the JSON-serializable guarantee scope mapping."""
        return {name: getattr(self, name) for name in self.__dataclass_fields__}

    def is_complete(self) -> bool:
        """Return whether every guarantee dimension is complete and proved."""
        return (
            self.termination == "proved"
            and self.exceptions in {"modeled", "none"}
            and self.integers == "exact"
            and self.floats in {"ieee754", "exact", "none"}
            and self.aliasing in {"modeled", "none"}
            and self.mutation in {"modeled", "none"}
            and self.environment == "closed"
            and self.python_version not in {"", "unknown"}
            and self.platform not in {"", "unknown"}
        )


@dataclass(frozen=True, slots=True)
class Evidence:
    """Evidence record attached to one proof obligation."""

    obligation_id: str
    contract_id: str
    contract_ids: tuple[str, ...]
    contract_digest: str
    adapter_id: str
    adapter_version: str
    backend_id: str
    backend_version: str
    solver_id: str | None
    solver_version: str | None
    translation_id: str
    status: Status
    guarantee_scope: GuaranteeScope | None = None
    bounds: dict[str, Any] | None = None
    assumptions: tuple[str, ...] = ()
    trusted_items: tuple[str, ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()
    provenance: str = "fresh"
    item_path: str | None = None
    options: dict[str, Any] | None = None
    attempts: tuple[Evidence, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable evidence mapping."""
        data: dict[str, Any] = {
            "obligation_id": self.obligation_id,
            "contract_id": self.contract_id,
            "contract_ids": list(self.contract_ids),
            "contract_digest": self.contract_digest,
            "adapter": {"id": self.adapter_id, "version": self.adapter_version},
            "backend": {
                "id": self.backend_id,
                "version": self.backend_version,
                "solver": None if self.solver_id is None else {"id": self.solver_id, "version": self.solver_version},
            },
            "translation_id": self.translation_id,
            "status": self.status.value,
            "guarantee_scope": None if self.guarantee_scope is None else self.guarantee_scope.to_dict(),
            "bounds": self.bounds,
            "assumptions": list(self.assumptions),
            "trusted_items": list(self.trusted_items),
            "diagnostics": [diagnostic.to_dict() for diagnostic in self.diagnostics],
            "provenance": self.provenance,
            "item_path": self.item_path,
            "options": self.options or {},
        }
        if self.attempts:
            data["attempts"] = [attempt.to_dict() for attempt in self.attempts]
        return data

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Evidence:
        """Parse and validate an evidence mapping."""
        raw_diagnostics = value.get("diagnostics", [])
        if not isinstance(raw_diagnostics, list):
            msg = "diagnostics must be a list"
            raise TypeError(msg)
        diagnostics = tuple(Diagnostic.from_dict(item) for item in raw_diagnostics if isinstance(item, dict))
        if len(diagnostics) != len(raw_diagnostics):
            msg = "diagnostic entries must be objects"
            raise TypeError(msg)
        adapter = value.get("adapter", {})
        backend = value.get("backend", {})
        solver = backend.get("solver") if isinstance(backend, dict) else None
        return cls(
            obligation_id=str(value["obligation_id"]),
            contract_id=str(value.get("contract_id", value["obligation_id"])),
            contract_ids=tuple(value.get("contract_ids", [])),
            contract_digest=str(value.get("contract_digest", "")),
            adapter_id=str(adapter.get("id", "unknown")),
            adapter_version=str(adapter.get("version", "unknown")),
            backend_id=str(backend.get("id", "unknown")),
            backend_version=str(backend.get("version", "unknown")),
            solver_id=None if solver is None else str(solver.get("id", "unknown")),
            solver_version=None if solver is None else str(solver.get("version", "unknown")),
            translation_id=str(value.get("translation_id", "unknown")),
            status=parse_status(str(value["status"])),
            guarantee_scope=GuaranteeScope.from_dict(value.get("guarantee_scope")),
            bounds=value.get("bounds"),
            assumptions=tuple(str(item) for item in value.get("assumptions", [])),
            trusted_items=tuple(str(item) for item in value.get("trusted_items", [])),
            diagnostics=diagnostics,
            provenance=str(value.get("provenance", "fresh")),
            item_path=value.get("item_path"),
            options=value.get("options"),
            attempts=tuple(
                cls.from_dict(item)
                for item in (value.get("attempts", []) if isinstance(value.get("attempts"), list) else [])
                if isinstance(item, dict)
            ),
        )


def downgrade_status(  # noqa: PLR0913 - all guarantee dimensions are explicit inputs
    *,
    status: Status,
    proof_strength: str,
    scope: GuaranteeScope | None,
    bounds: dict[str, Any] | None,
    assumptions: tuple[str, ...],
    trusted_items: tuple[str, ...],
) -> Status:
    """Downgrade a proved claim to the strongest honest status."""
    if status is not Status.PROVED:
        return status
    if proof_strength == "bounded":
        result = Status.BOUNDED_PROVED
    elif proof_strength == "runtime":
        result = Status.RUNTIME_ONLY
    elif proof_strength != "unbounded":
        result = Status.UNKNOWN
    elif bounds is not None and bounds != {}:
        result = Status.BOUNDED_PROVED
    elif scope is None or not scope.is_complete():
        result = Status.UNKNOWN
    elif assumptions or trusted_items:
        result = Status.TRUSTED
    else:
        result = Status.PROVED
    return result


@dataclass(frozen=True, slots=True)
class GateResult:
    """Aggregated gate result for a set of evidences."""

    require: str
    passed: bool
    total: int
    unsatisfied: tuple[Evidence, ...]
    counts: dict[str, int]


_GATE_PASSING_STATUSES: dict[str, frozenset[Status]] = {
    "proved": frozenset({Status.PROVED}),
    "no-counterexample": frozenset({Status.PROVED, Status.NO_COUNTEREXAMPLE}),
}


def evaluate_gate(evidences: tuple[Evidence, ...] | list[Evidence], *, require: str = "proved") -> GateResult:
    """Evaluate whether every evidence satisfies the requested gate."""
    passing = _GATE_PASSING_STATUSES.get(require)
    if passing is None:
        msg = f"unsupported require value: {require!r}"
        raise ValueError(msg)
    counts = {status.value: 0 for status in ALL_STATUSES}
    unsatisfied: list[Evidence] = []
    for evidence in evidences:
        counts[evidence.status.value] = counts.get(evidence.status.value, 0) + 1
        if evidence.status not in passing:
            unsatisfied.append(evidence)
    total = len(evidences)
    passed = total > 0 and not unsatisfied
    return GateResult(require=require, passed=passed, total=total, unsatisfied=tuple(unsatisfied), counts=counts)
