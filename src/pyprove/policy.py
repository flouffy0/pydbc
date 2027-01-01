"""Expiring baseline parsing and diagnostic suppression policy."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from pyprove.diagnostics import Diagnostic
from pyprove.errors import ConfigError

BASELINE_SCHEMA = "pyprove.baseline.v1"


@dataclass(frozen=True, slots=True)
class BaselineEntry:
    """One expiring baseline entry for a diagnostic code and path."""

    code: str
    path: str
    owner: str
    expires: date
    reason: str
    obligation_id: str | None = None
    function_id: str | None = None

    def matches(self, diagnostic: Diagnostic) -> bool:
        """Return whether this baseline entry matches a diagnostic."""
        if diagnostic.code != self.code:
            return False
        if self.path != (diagnostic.path or ""):
            return False
        if self.obligation_id is not None and diagnostic.obligation_id != self.obligation_id:
            return False
        return not (self.function_id is not None and diagnostic.function_id != self.function_id)


def parse_baseline(raw: object) -> tuple[BaselineEntry, ...]:
    """Validate and parse a baseline document into entries."""
    if not isinstance(raw, dict) or raw.get("schema") != BASELINE_SCHEMA:
        msg = f"baseline must have schema {BASELINE_SCHEMA}"
        raise ConfigError(msg, code="PYPROVE-BASELINE-001")
    entries_raw = raw.get("entries")
    if not isinstance(entries_raw, list):
        msg = "baseline entries must be a list"
        raise ConfigError(msg, code="PYPROVE-BASELINE-001")
    entries: list[BaselineEntry] = []
    for index, item in enumerate(entries_raw):
        if not isinstance(item, dict):
            msg = f"baseline entry {index} must be an object"
            raise ConfigError(msg, code="PYPROVE-BASELINE-001")
        for required in ("code", "path", "owner", "expires", "reason"):
            if not isinstance(item.get(required), str) or not item[required].strip():
                msg = f"baseline entry {index} needs non-empty {required}"
                raise ConfigError(msg, code="PYPROVE-BASELINE-001")
        try:
            expires = date.fromisoformat(item["expires"])
        except ValueError as exc:
            msg = f"baseline entry {index} has invalid expires date"
            raise ConfigError(msg, code="PYPROVE-BASELINE-001") from exc
        for optional in ("obligation_id", "function_id"):
            if optional in item and not isinstance(item[optional], str):
                msg = f"baseline entry {index} {optional} must be a string"
                raise ConfigError(msg, code="PYPROVE-BASELINE-001")
        entries.append(
            BaselineEntry(
                code=item["code"],
                path=item["path"],
                owner=item["owner"],
                expires=expires,
                reason=item["reason"],
                obligation_id=item.get("obligation_id"),
                function_id=item.get("function_id"),
            )
        )
    return tuple(entries)


def load_baseline(path: str | Path) -> tuple[BaselineEntry, ...]:
    """Load baseline entries from a JSON file."""
    target = Path(path)
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        msg = f"cannot read baseline {target}: {exc}"
        raise ConfigError(msg, code="PYPROVE-BASELINE-001") from exc
    return parse_baseline(raw)


def apply_baseline(
    diagnostics: tuple[Diagnostic, ...] | list[Diagnostic],
    entries: tuple[BaselineEntry, ...],
    today: date,
) -> tuple[list[Diagnostic], list[Diagnostic]]:
    """Split diagnostics into remaining and suppressed lists for a date."""
    remaining: list[Diagnostic] = []
    suppressed: list[Diagnostic] = []
    for diagnostic in diagnostics:
        matching = [entry for entry in entries if entry.matches(diagnostic)]
        active = [entry for entry in matching if entry.expires >= today]
        expired = [entry for entry in matching if entry.expires < today]
        if active:
            suppressed.append(diagnostic)
            continue
        if expired:
            remaining.append(
                Diagnostic(
                    code="PYPROVE-BASELINE-EXPIRED",
                    message=f"baseline for {diagnostic.code} on {diagnostic.path or diagnostic.obligation_id} expired on {expired[0].expires.isoformat()}",
                    severity="error",
                    path=diagnostic.path,
                    line=diagnostic.line,
                    column=diagnostic.column,
                    obligation_id=diagnostic.obligation_id,
                )
            )
        remaining.append(diagnostic)
    remaining.sort(key=lambda diagnostic: diagnostic.sort_key())
    return remaining, suppressed
