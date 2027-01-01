"""Diagnostic records shared by extraction, preflight, rules and adapters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """One structured diagnostic with a stable code and optional source location."""

    code: str
    message: str
    severity: str = "error"
    path: str | None = None
    line: int | None = None
    column: int | None = None
    function_id: str | None = None
    obligation_id: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable diagnostic mapping."""
        data: dict[str, Any] = {
            "code": self.code,
            "message": self.message,
            "severity": self.severity,
        }
        if self.path is not None:
            data["path"] = self.path
        if self.line is not None:
            data["line"] = self.line
        if self.column is not None:
            data["column"] = self.column
        if self.function_id is not None:
            data["function_id"] = self.function_id
        if self.obligation_id is not None:
            data["obligation_id"] = self.obligation_id
        return data

    def sort_key(self) -> tuple[str, str, int, int, str]:
        """Return the deterministic ordering key for diagnostics."""
        return (
            self.path or "",
            self.code,
            self.line or 0,
            self.column or 0,
            self.message,
        )
