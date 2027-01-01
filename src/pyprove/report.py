"""JSON, human and SARIF report rendering for verification results."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

from pyprove.status import ALL_STATUSES, Status

if TYPE_CHECKING:
    from pyprove.verify import VerifyResult

REPORT_SCHEMA = "pyprove.report.v1"


def selected_evidences(result: VerifyResult, view: str) -> tuple[Any, ...]:
    """Select all or unsatisfied evidences for the requested view."""
    if view == "all":
        return result.evidences
    if view == "unsatisfied":
        return tuple(evidence for evidence in result.evidences if evidence.status is not Status.PROVED)
    msg = f"unknown view: {view!r}"
    raise ValueError(msg)


def build_report_dict(result: VerifyResult, *, view: str = "unsatisfied") -> dict[str, Any]:
    """Build the JSON-serializable verification report."""
    evidence_rows = selected_evidences(result, view)
    return {
        "schema": REPORT_SCHEMA,
        "view": view,
        "require": result.gate.require,
        "passed": result.passed,
        "scope": {"functions": list(result.selected_functions)},
        "summary": {
            "total": result.gate.total,
            "counts": {status.value: result.gate.counts.get(status.value, 0) for status in ALL_STATUSES},
        },
        "obligations": [evidence.to_dict() for evidence in evidence_rows],
        "rules": [diagnostic.to_dict() for diagnostic in result.rules.diagnostics],
        "diagnostics": [diagnostic.to_dict() for diagnostic in result.manifest.diagnostics],
        "preflight": None
        if result.preflight is None
        else {
            "ok": result.preflight.ok,
            "version": result.preflight.version,
            "diagnostics": [diagnostic.to_dict() for diagnostic in result.preflight.diagnostics],
        },
    }


def render_json(result: VerifyResult, *, view: str = "unsatisfied") -> str:
    """Render a verification result as canonical JSON."""
    return json.dumps(build_report_dict(result, view=view), sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def render_human(result: VerifyResult, *, view: str = "unsatisfied") -> str:  # noqa: C901 - report formatting
    """Render a verification result as a human-readable summary."""
    lines: list[str] = []
    lines.append(f"pyprove verify ({'PASS' if result.passed else 'FAIL'})")
    lines.append(f"require={result.gate.require} view={view} total={result.gate.total}")
    counts = " ".join(f"{status.value}={result.gate.counts.get(status.value, 0)}" for status in ALL_STATUSES)
    lines.append(f"counts: {counts}")
    rows = selected_evidences(result, view)
    if rows:
        lines.append("obligations:")
        for evidence in rows:
            line = f"  {evidence.status.value:15s} {evidence.obligation_id}"
            if evidence.bounds:
                line += f" bounds={evidence.bounds}"
            if evidence.assumptions:
                line += f" assumptions={list(evidence.assumptions)}"
            if evidence.trusted_items:
                line += f" trusted={list(evidence.trusted_items)}"
            line += f" provenance={evidence.provenance}"
            lines.append(line)
            lines.extend(f"    {diagnostic.code}: {diagnostic.message}" for diagnostic in evidence.diagnostics)
            if evidence.attempts:
                lines.append("    attempts:")
                for attempt in evidence.attempts:
                    lines.append(f"      {attempt.backend_id} {attempt.status.value} provenance={attempt.provenance}")
                    lines.extend(
                        f"        {diagnostic.code}: {diagnostic.message}" for diagnostic in attempt.diagnostics
                    )
    else:
        lines.append("obligations: none")
    if result.rules.diagnostics:
        lines.append("rules:")
        for diagnostic in result.rules.diagnostics:
            location = diagnostic.path or diagnostic.function_id or diagnostic.obligation_id or "-"
            suffix = f":{diagnostic.line}" if diagnostic.line is not None else ""
            lines.append(f"  {diagnostic.severity:5s} {diagnostic.code} {location}{suffix}: {diagnostic.message}")
    if result.manifest.diagnostics:
        lines.append("extraction:")
        lines.extend(f"  {diagnostic.code}: {diagnostic.message}" for diagnostic in result.manifest.diagnostics)
    if result.preflight is not None and result.preflight.version != "disabled":
        lines.append(f"preflight: {'ok' if result.preflight.ok else 'failed'} {result.preflight.version}")
    return "\n".join(lines) + "\n"


def render_sarif(result: VerifyResult, *, view: str = "unsatisfied") -> str:
    """Render rule and obligation findings as a SARIF 2.1.0 document."""
    rules: dict[str, dict[str, Any]] = {}
    results: list[dict[str, Any]] = []
    for diagnostic in result.rules.diagnostics:
        rules.setdefault(
            diagnostic.code,
            {
                "id": diagnostic.code,
                "name": diagnostic.code,
                "shortDescription": {"text": diagnostic.code},
            },
        )
        location: dict[str, Any] = {}
        if diagnostic.path is not None and diagnostic.path != "":
            region: dict[str, Any] = {}
            if diagnostic.line is not None:
                region["startLine"] = diagnostic.line
            if diagnostic.column is not None:
                region["startColumn"] = diagnostic.column
            location = {"physicalLocation": {"artifactLocation": {"uri": diagnostic.path}, "region": region}}
        results.append(
            {
                "ruleId": diagnostic.code,
                "level": "error" if diagnostic.severity == "error" else "warning",
                "message": {"text": diagnostic.message},
                "locations": [location] if location else [],
            }
        )
    for evidence in selected_evidences(result, view):
        if evidence.status is Status.PROVED:
            continue
        rule_id = f"PYPROVE-{evidence.status.value.upper()}"
        rules.setdefault(rule_id, {"id": rule_id, "name": rule_id, "shortDescription": {"text": rule_id}})
        message = f"{evidence.obligation_id} is {evidence.status.value}, not proved"
        if evidence.diagnostics:
            message += ": " + "; ".join(diagnostic.message for diagnostic in evidence.diagnostics)
        results.append(
            {
                "ruleId": rule_id,
                "level": "error",
                "message": {"text": message},
                "locations": [],
                "properties": {
                    "obligation_id": evidence.obligation_id,
                    "provenance": evidence.provenance,
                    "attempts": [
                        {
                            "backend_id": attempt.backend_id,
                            "status": attempt.status.value,
                            "provenance": attempt.provenance,
                            "diagnostic_codes": [diagnostic.code for diagnostic in attempt.diagnostics],
                        }
                        for attempt in evidence.attempts
                    ],
                },
            }
        )
    document = {
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "pyprove",
                        "version": "0.1.0",
                        "rules": [rules[key] for key in sorted(rules)],
                    }
                },
                "results": results,
            }
        ],
    }
    return json.dumps(document, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
