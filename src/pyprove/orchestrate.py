"""Deterministic fail-closed aggregation of multi-prover attempts."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

from pyprove.diagnostics import Diagnostic
from pyprove.status import Evidence, Status

if TYPE_CHECKING:
    from pyprove.models import FunctionRecord

BACKEND_CONFLICT_CODE = "PYPROVE-BACKEND-CONFLICT"
_INSUFFICIENT_RANK = {
    Status.TRUSTED: 0,
    Status.BOUNDED_PROVED: 1,
    Status.RUNTIME_ONLY: 2,
    Status.UNKNOWN: 3,
    Status.UNSUPPORTED: 4,
    Status.UNCONTRACTED: 5,
    Status.PROVED: 6,
}


def is_complete_proved(evidence: Evidence) -> bool:
    """Return whether one attempt is a complete unbounded proved result."""
    return (
        evidence.status is Status.PROVED
        and evidence.guarantee_scope is not None
        and evidence.guarantee_scope.is_complete()
        and (evidence.bounds is None or evidence.bounds == {})
        and not evidence.assumptions
        and not evidence.trusted_items
    )


def _conflict_diagnostic(record: FunctionRecord, attempts: tuple[Evidence, ...]) -> Diagnostic | None:
    proved = [attempt.backend_id for attempt in attempts if is_complete_proved(attempt)]
    if not proved:
        return None
    failed = [attempt.backend_id for attempt in attempts if attempt.status is Status.FAILED]
    errors = [attempt.backend_id for attempt in attempts if attempt.status is Status.ERROR]
    if not failed and not errors:
        return None
    detail = ", ".join(f"{attempt.backend_id}={attempt.status.value}" for attempt in attempts)
    return Diagnostic(
        code=BACKEND_CONFLICT_CODE,
        message=f"conflicting backend verdicts for {record.obligation_id}: {detail}",
        severity="error",
        path=record.path,
        line=record.line,
        column=record.column,
        function_id=record.item_path,
        obligation_id=record.obligation_id,
    )


def _combined_diagnostics(representative: Evidence, conflict: Diagnostic | None) -> tuple[Diagnostic, ...]:
    unique: dict[tuple[object, ...], Diagnostic] = {}
    for diagnostic in representative.diagnostics:
        key = (
            diagnostic.code,
            diagnostic.message,
            diagnostic.severity,
            diagnostic.path,
            diagnostic.line,
            diagnostic.column,
            diagnostic.function_id,
            diagnostic.obligation_id,
        )
        unique.setdefault(key, diagnostic)
    if conflict is not None:
        key = (
            conflict.code,
            conflict.message,
            conflict.severity,
            conflict.path,
            conflict.line,
            conflict.column,
            conflict.function_id,
            conflict.obligation_id,
        )
        unique.setdefault(key, conflict)
    return tuple(sorted(unique.values(), key=lambda diagnostic: diagnostic.sort_key()))


def aggregate_attempts(record: FunctionRecord, attempts: tuple[Evidence, ...]) -> Evidence:
    """Aggregate ordered per-candidate attempts into one fail-closed evidence record."""
    if not attempts:
        msg = f"cannot aggregate empty backend attempts for {record.obligation_id}"
        raise ValueError(msg)
    clean_attempts = tuple(replace(attempt, attempts=()) for attempt in attempts)
    failed = [attempt for attempt in clean_attempts if attempt.status is Status.FAILED]
    errors = [attempt for attempt in clean_attempts if attempt.status is Status.ERROR]
    proved = [attempt for attempt in clean_attempts if is_complete_proved(attempt)]
    if failed:
        representative = failed[0]
    elif errors:
        representative = errors[0]
    elif proved:
        representative = proved[0]
    else:
        representative = min(
            clean_attempts,
            key=lambda attempt: _INSUFFICIENT_RANK.get(attempt.status, 99),
        )
    conflict = _conflict_diagnostic(record, clean_attempts)
    if failed:
        status = Status.FAILED
    elif errors:
        status = Status.ERROR
    elif proved:
        status = Status.PROVED
    elif representative.status is Status.PROVED:
        status = Status.UNKNOWN
    else:
        status = representative.status
    provenance = "cache" if all(attempt.provenance == "cache" for attempt in clean_attempts) else "fresh"
    return Evidence(
        obligation_id=record.obligation_id,
        contract_id=record.obligation_id,
        contract_ids=record.contract_ids(),
        contract_digest=record.bundle_digest,
        adapter_id=representative.adapter_id,
        adapter_version=representative.adapter_version,
        backend_id=representative.backend_id,
        backend_version=representative.backend_version,
        solver_id=representative.solver_id,
        solver_version=representative.solver_version,
        translation_id=representative.translation_id,
        status=status,
        guarantee_scope=representative.guarantee_scope if status is representative.status else None,
        bounds=representative.bounds if status is representative.status else None,
        assumptions=representative.assumptions if status is representative.status else (),
        trusted_items=representative.trusted_items if status is representative.status else (),
        diagnostics=_combined_diagnostics(representative, conflict),
        provenance=provenance,
        item_path=record.item_path,
        options=representative.options,
        attempts=clean_attempts,
    )
