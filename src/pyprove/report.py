"""JSON, human and SARIF report rendering for verification results."""

from __future__ import annotations

import json
import os
import shutil
import sys
from typing import TYPE_CHECKING, Any

from pyprove.status import ALL_STATUSES, Status

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pyprove.diagnostics import Diagnostic
    from pyprove.models import FunctionRecord
    from pyprove.verify import VerifyResult

REPORT_SCHEMA = "pyprove.report.v1"
BACKEND_CONFLICT_CODE = "PYPROVE-BACKEND-CONFLICT"

_ANSI_COLORS = {
    "red": "31",
    "green": "32",
    "yellow": "33",
    "blue": "34",
    "magenta": "35",
    "cyan": "36",
    "white": "37",
}
_RESET = "\x1b[0m"
_STATUS_COLORS = {
    Status.PROVED: "green",
    Status.FAILED: "red",
    Status.ERROR: "red",
    Status.BOUNDED_PROVED: "yellow",
    Status.RUNTIME_ONLY: "yellow",
    Status.TRUSTED: "yellow",
    Status.UNCONTRACTED: "yellow",
    Status.UNKNOWN: "cyan",
    Status.UNSUPPORTED: "cyan",
}
_SEVERITY_COLORS = {"error": "red", "warn": "yellow", "warning": "yellow", "info": "cyan"}
_CODE_HINTS = {
    BACKEND_CONFLICT_CODE: "resolve the conflicting failed/error verdict or remove the disagreeing candidate",
    "PYPROVE-UNSUPPORTED-CAPABILITY": "configure a candidate backend that declares the required v2_features",
    "PYPROVE-UNSUPPORTED": "simplify the obligation to the supported v2 subset or choose a capable backend",
    "PYPROVE-PROTOCOL-ERROR": "check the adapter command, timeout, exit status and JSON Lines responses",
    "PYPROVE-PROTOCOL-TIMEOUT": "raise timeout_ms or choose a faster candidate backend",
    "PYPROVE-RULE-FAILED": "fix the failing obligation or adjust [tool.pyprove.rules] and overrides",
    "PYPROVE-RULE-UNCONTRACTED": "add requires/ensures clauses or adjust the uncontracted rule",
    "PYPROVE-RULE-UNPROVED": "discharge the obligation or adjust the unproved rule severities",
    "PYPROVE-RULE-ZERO-SCOPE": "make the strict override include at least one function",
    "PYPROVE-RULE-ZERO-OBLIGATIONS": "make the strict override include a contracted function",
}
_PREFIX_HINTS = (
    ("PYPROVE-PREFLIGHT-", "fix the reported ruff/ty preflight diagnostic and rerun"),
    ("PYPROVE-PROTOCOL-", "check adapter configuration and JSON Lines protocol responses"),
    ("PYPROVE-RULE-", "adjust [tool.pyprove.rules]/overrides or fix the reported obligation"),
    ("PYPROVE-MIGRATION-", "rewrite v0.1 contracts with @pyprove and lazy body calls"),
)
_STATUS_HINTS = {
    Status.FAILED: "backend reported a counterexample or violated obligation; inspect witness/details and fix the code or contract",
    Status.BOUNDED_PROVED: "bounded evidence never satisfies the strict proved gate; use a complete unbounded candidate",
    Status.RUNTIME_ONLY: "runtime checks do not prove obligations; configure a static proof backend",
    Status.TRUSTED: "discharge assumptions and trusted items before the strict proved gate can pass",
    Status.UNKNOWN: "backend could not decide; inspect diagnostics and try another candidate",
    Status.UNSUPPORTED: "this obligation is outside a candidate capability set; configure a compatible backend",
    Status.ERROR: "adapter or infrastructure failure; check configuration and adapter diagnostics",
    Status.UNCONTRACTED: "add contract clauses or adjust the uncontracted rule",
}


def selected_evidences(result: VerifyResult, view: str) -> tuple[Any, ...]:
    """Select all or unsatisfied evidences for the requested view."""
    if view == "all":
        return tuple(result.evidences)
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
            "cache_hits": result.cache_hits,
            "fresh_obligations": result.fresh_obligations,
            "adapter_spawns": result.adapter_spawns,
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


def resolve_color(mode: str = "auto", *, env: Mapping[str, str] | None = None, stream: object | None = None) -> bool:
    """Return whether ANSI color should be emitted for human output."""
    if mode == "never":
        return False
    if mode == "always":
        return True
    if mode != "auto":
        msg = f"unknown color mode: {mode!r}"
        raise ValueError(msg)
    values = os.environ if env is None else env
    if values.get("NO_COLOR", "") != "":
        return False
    force = values.get("FORCE_COLOR", "")
    if force not in {"", "0"}:
        return True
    if values.get("TERM", "") == "dumb":
        return False
    target = sys.stdout if stream is None else stream
    isatty = getattr(target, "isatty", None)
    return bool(isatty()) if callable(isatty) else False


def _paint(text: str, color_name: str, *, enabled: bool) -> str:
    if not enabled:
        return text
    code = _ANSI_COLORS.get(color_name)
    if code is None:
        return text
    return f"\x1b[{code}m{text}{_RESET}"


def _terminal_width(width: int | None) -> int:
    columns = width if width is not None else shutil.get_terminal_size((80, 24)).columns
    return max(40, min(120, columns))


def _wrap_prefixed(prefix: str, body: str, width: int, *, continuation: str | None = None) -> list[str]:
    if len(prefix) > width - 1:
        prefix = prefix[: max(1, width - 3)] + ".. "
    cont = " " * len(prefix) if continuation is None else continuation
    if len(cont) > width - 1:
        cont = cont[: max(1, width - 3)] + ".. "
    text = " ".join(body.split())
    if not text:
        return [prefix.rstrip()]
    lines: list[str] = []
    remaining = text
    current = prefix
    while remaining:
        available = max(1, width - len(current))
        if len(remaining) <= available:
            lines.append(current + remaining)
            break
        split = remaining.rfind(" ", 0, available + 1)
        if split <= 0:
            split = available
        lines.append(current + remaining[:split].rstrip())
        remaining = remaining[split:].lstrip()
        current = cont
    return lines


def _format_location(path: str | None, line: int | None, column: int | None) -> str:
    if path is None or path == "":
        return "-"
    location = path
    if line is not None:
        location += f":{line}"
    if column is not None:
        location += f":{column}"
    return location


def _inline_json(value: dict[str, Any]) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _code_hint(code: str) -> str | None:
    hint = _CODE_HINTS.get(code)
    if hint is not None:
        return hint
    for prefix, prefix_hint in _PREFIX_HINTS:
        if code.startswith(prefix):
            return prefix_hint
    return None


def _hints_for_evidence(status: Status, diagnostics: tuple[Diagnostic, ...]) -> tuple[str, ...]:
    hints: list[str] = []
    for diagnostic in diagnostics:
        hint = _code_hint(diagnostic.code)
        if hint is not None and hint not in hints:
            hints.append(hint)
    status_hint = _STATUS_HINTS.get(status)
    if status is not Status.PROVED and status_hint is not None and status_hint not in hints:
        hints.append(status_hint)
    return tuple(hints)


def _hints_for_diagnostics(diagnostics: tuple[Diagnostic, ...]) -> tuple[str, ...]:
    hints: list[str] = []
    for diagnostic in diagnostics:
        hint = _code_hint(diagnostic.code)
        if hint is not None and hint not in hints:
            hints.append(hint)
    if not hints and diagnostics:
        hints.append("inspect the diagnostic message and source location")
    return tuple(hints)


def _render_diagnostic(diagnostic: Diagnostic, width: int, *, color: bool, indent: str) -> list[str]:
    severity_color = _SEVERITY_COLORS.get(diagnostic.severity, "white")
    severity = _paint(f"[{diagnostic.severity}]", severity_color, enabled=color)
    lines = _wrap_prefixed(
        indent, f"{severity} {diagnostic.code}: {diagnostic.message}", width, continuation=f"{indent}  "
    )
    parts: list[str] = []
    location = _format_location(diagnostic.path, diagnostic.line, diagnostic.column)
    if location != "-":
        parts.append(f"at {location}")
    if diagnostic.function_id is not None:
        parts.append(f"function={diagnostic.function_id}")
    if diagnostic.obligation_id is not None:
        parts.append(f"obligation={diagnostic.obligation_id}")
    if parts:
        lines.extend(_wrap_prefixed(f"{indent}  ", " ".join(parts), width, continuation=f"{indent}    "))
    if diagnostic.witness is not None:
        lines.extend(
            _wrap_prefixed(
                f"{indent}  ",
                f"witness: {_inline_json(diagnostic.witness)}",
                width,
                continuation=f"{indent}    ",
            )
        )
    if diagnostic.details is not None:
        lines.extend(
            _wrap_prefixed(
                f"{indent}  ",
                f"details: {_inline_json(diagnostic.details)}",
                width,
                continuation=f"{indent}    ",
            )
        )
    return lines


def _render_clauses(record: FunctionRecord | None, width: int) -> list[str]:
    if record is None or not record.contracts:
        return []
    lines = ["  clauses:"]
    for contract in record.contracts:
        location = _format_location(contract.file, contract.line, contract.column)
        kind = contract.kind if contract.loop is None else f"{contract.kind}[loop={contract.loop}]"
        clause = f"{kind} {contract.contract_id(record.item_path)} at {location}: {contract.canonical}"
        lines.extend(_wrap_prefixed("    ", clause, width, continuation="      "))
    return lines


def _render_attempts(evidence: Any, width: int, *, color: bool) -> list[str]:  # noqa: ANN401 - Evidence is imported lazily
    if not evidence.attempts:
        return []
    lines = ["  attempts:"]
    for index, attempt in enumerate(evidence.attempts, start=1):
        text = (
            f"[{index}] backend={attempt.backend_id} status={attempt.status.value} "
            f"provenance={attempt.provenance} version={attempt.backend_version}"
        )
        if attempt.solver_id is not None:
            text += f" solver={attempt.solver_id}@{attempt.solver_version or 'unknown'}"
        lines.extend(_wrap_prefixed("    ", text, width, continuation="      "))
        if len(evidence.attempts) > 1:
            for diagnostic in attempt.diagnostics:
                lines.extend(_render_diagnostic(diagnostic, width, color=color, indent="      "))
    return lines


def _render_obligation(
    evidence: Any,  # noqa: ANN401 - Evidence is imported lazily
    record: FunctionRecord | None,
    width: int,
    *,
    color: bool,
) -> list[str]:
    lines = _wrap_prefixed("obligation: ", evidence.obligation_id, width, continuation="            ")
    status_color = _STATUS_COLORS.get(evidence.status, "white")
    lines.extend(
        _wrap_prefixed(
            "  status: ",
            _paint(evidence.status.value, status_color, enabled=color),
            width,
            continuation="          ",
        )
    )
    item = evidence.item_path or (record.item_path if record is not None else "-")
    lines.extend(_wrap_prefixed("  item: ", item, width, continuation="        "))
    provenance_color = "cyan" if evidence.provenance == "cache" else "white"
    lines.extend(
        _wrap_prefixed(
            "  provenance: ",
            _paint(evidence.provenance, provenance_color, enabled=color),
            width,
            continuation="              ",
        )
    )
    if record is not None:
        lines.extend(
            _wrap_prefixed(
                "  location: ",
                _format_location(record.path, record.line, record.column),
                width,
                continuation="            ",
            )
        )
    lines.extend(_render_clauses(record, width))
    if evidence.bounds:
        lines.extend(_wrap_prefixed("  bounds: ", _inline_json(evidence.bounds), width, continuation="          "))
    if evidence.assumptions:
        lines.extend(
            _wrap_prefixed("  assumptions: ", ", ".join(evidence.assumptions), width, continuation="               ")
        )
    if evidence.trusted_items:
        lines.extend(
            _wrap_prefixed(
                "  trusted_items: ", ", ".join(evidence.trusted_items), width, continuation="                 "
            )
        )
    if evidence.diagnostics:
        lines.append("  diagnostics:")
        for diagnostic in evidence.diagnostics:
            lines.extend(_render_diagnostic(diagnostic, width, color=color, indent="    "))
    lines.extend(_render_attempts(evidence, width, color=color))
    conflict = next(
        (diagnostic for diagnostic in evidence.diagnostics if diagnostic.code == BACKEND_CONFLICT_CODE), None
    )
    if conflict is not None:
        lines.extend(_wrap_prefixed("  conflict: ", conflict.message, width, continuation="            "))
    all_diagnostics = list(evidence.diagnostics)
    for attempt in evidence.attempts:
        all_diagnostics.extend(attempt.diagnostics)
    for hint in _hints_for_evidence(evidence.status, tuple(all_diagnostics)):
        lines.extend(_wrap_prefixed("  hint: ", hint, width, continuation="        "))
    return lines


def _render_section(
    title: str, diagnostics: tuple[Diagnostic, ...], width: int, *, color: bool, indent: str
) -> list[str]:
    lines: list[str] = [title]
    for diagnostic in diagnostics:
        lines.extend(_render_diagnostic(diagnostic, width, color=color, indent=indent))
    for hint in _hints_for_diagnostics(diagnostics):
        lines.extend(_wrap_prefixed(f"{indent}hint: ", hint, width, continuation=f"{indent}      "))
    return lines


def render_human(
    result: VerifyResult,
    *,
    view: str = "unsatisfied",
    color: bool = False,
    width: int | None = None,
) -> str:
    """Render a verification result as an explanatory human-readable report."""
    line_width = _terminal_width(width)
    lines: list[str] = []
    verdict = "PASS" if result.passed else "FAIL"
    verdict_color = "green" if result.passed else "red"
    lines.append(f"pyprove verify [{_paint(verdict, verdict_color, enabled=color)}]")
    gate_state = "passed" if result.gate.passed else "failed"
    lines.extend(
        _wrap_prefixed(
            "gate: ",
            (
                f"require={result.gate.require} passed={gate_state} total={result.gate.total} "
                f"unsatisfied={len(result.gate.unsatisfied)}"
            ),
            line_width,
            continuation="      ",
        )
    )
    counts = " ".join(f"{status.value}={result.gate.counts.get(status.value, 0)}" for status in ALL_STATUSES)
    lines.extend(_wrap_prefixed("counts: ", counts, line_width, continuation="        "))
    cache_summary = f"hits={result.cache_hits} fresh={result.fresh_obligations} adapter_spawns={result.adapter_spawns}"
    lines.extend(_wrap_prefixed("cache: ", cache_summary, line_width, continuation="       "))
    rows = selected_evidences(result, view)
    if rows:
        lines.extend(_wrap_prefixed("obligations: ", f"{len(rows)} shown of {result.gate.total}", line_width))
        records = {function.obligation_id: function for function in result.manifest.functions}
        for evidence in rows:
            lines.extend(_render_obligation(evidence, records.get(evidence.obligation_id), line_width, color=color))
    else:
        suffix = " (use --all to show proved obligations)" if result.gate.total else ""
        lines.extend(_wrap_prefixed("obligations: ", f"none{suffix}", line_width))
    if result.rules.diagnostics:
        lines.extend(
            _render_section(
                f"rules: {len(result.rules.diagnostics)} diagnostic(s)",
                result.rules.diagnostics,
                line_width,
                color=color,
                indent="  ",
            )
        )
    else:
        lines.append("rules: ok")
    if result.preflight is None:
        lines.append("preflight: not run")
    elif result.preflight.version == "disabled":
        lines.append("preflight: disabled")
    else:
        state = "ok" if result.preflight.ok else "failed"
        lines.extend(
            _wrap_prefixed(
                "preflight: ",
                f"{state} version={result.preflight.version}",
                line_width,
                continuation="           ",
            )
        )
        if result.preflight.diagnostics:
            lines.extend(
                _render_section("  diagnostics:", result.preflight.diagnostics, line_width, color=color, indent="    ")
            )
        elif not result.preflight.ok:
            lines.extend(
                _wrap_prefixed("  hint: ", "fix the preflight failure and rerun", line_width, continuation="        ")
            )
    if result.manifest.diagnostics:
        lines.extend(_render_section("extraction:", result.manifest.diagnostics, line_width, color=color, indent="  "))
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
