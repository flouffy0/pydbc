from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyprove.diagnostics import Diagnostic
from pyprove.errors import ConfigError

RETIREMENT_SCHEMA = "pyprove.retirement.v1"


@dataclass(frozen=True, slots=True)
class RetirementRecord:
    test_nodeid: str
    obligation_ids: tuple[str, ...]
    proof_evidence: tuple[str, ...]
    vacuity_evidence: tuple[str, ...]
    mutation_evidence: tuple[str, ...]
    owner: str
    approved: bool


def _string_tuple(raw: Any, field: str, *, required: bool = False) -> tuple[str, ...]:
    if raw is None and not required:
        return ()
    if not isinstance(raw, list) or any(not isinstance(item, str) or not item.strip() for item in raw):
        raise ConfigError(f"retirement {field} must be a list of non-empty strings", code="PYPROVE-RETIREMENT-001")
    return tuple(raw)


def parse_retirement(raw: Any) -> RetirementRecord:
    if not isinstance(raw, dict) or raw.get("schema") != RETIREMENT_SCHEMA:
        raise ConfigError(f"retirement record must have schema {RETIREMENT_SCHEMA}", code="PYPROVE-RETIREMENT-001")
    nodeid = raw.get("test_nodeid")
    owner = raw.get("owner")
    approved = raw.get("approved")
    if not isinstance(nodeid, str) or not nodeid.strip():
        raise ConfigError("retirement test_nodeid is required", code="PYPROVE-RETIREMENT-001")
    if not isinstance(owner, str) or not owner.strip():
        raise ConfigError("retirement owner is required", code="PYPROVE-RETIREMENT-001")
    if not isinstance(approved, bool):
        raise ConfigError("retirement approved must be a boolean", code="PYPROVE-RETIREMENT-001")
    return RetirementRecord(
        test_nodeid=nodeid,
        obligation_ids=_string_tuple(raw.get("obligation_ids"), "obligation_ids", required=True),
        proof_evidence=_string_tuple(raw.get("proof_evidence"), "proof_evidence", required=True),
        vacuity_evidence=_string_tuple(raw.get("vacuity_evidence"), "vacuity_evidence", required=True),
        mutation_evidence=_string_tuple(raw.get("mutation_evidence"), "mutation_evidence", required=True),
        owner=owner,
        approved=approved,
    )


def validate_retirement(record: RetirementRecord) -> tuple[Diagnostic, ...]:
    diagnostics: list[Diagnostic] = []
    checks = (
        ("obligation_ids", record.obligation_ids, "PYPROVE-RETIREMENT-MISSING-OBLIGATIONS"),
        ("proof_evidence", record.proof_evidence, "PYPROVE-RETIREMENT-MISSING-PROOF"),
        ("vacuity_evidence", record.vacuity_evidence, "PYPROVE-RETIREMENT-MISSING-VACUITY"),
        ("mutation_evidence", record.mutation_evidence, "PYPROVE-RETIREMENT-MISSING-MUTATION"),
    )
    for field, values, code in checks:
        if not values:
            diagnostics.append(
                Diagnostic(code=code, message=f"retirement record is missing {field}", function_id=record.test_nodeid)
            )
    if not record.approved:
        diagnostics.append(
            Diagnostic(
                code="PYPROVE-RETIREMENT-UNAPPROVED",
                message="retirement record requires owner approval before any test removal",
                function_id=record.test_nodeid,
            )
        )
    return tuple(diagnostics)


def load_retirement(path: str | Path) -> RetirementRecord:
    target = Path(path)
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ConfigError(f"cannot read retirement record {target}: {exc}", code="PYPROVE-RETIREMENT-001") from exc
    return parse_retirement(raw)
