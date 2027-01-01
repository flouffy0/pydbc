"""Diagnostic records shared by extraction, preflight, rules and adapters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


def _optional_string(value: dict[str, Any], key: str) -> str | None:
    raw = value.get(key)
    if raw is not None and not isinstance(raw, str):
        msg = f"diagnostic {key} must be a string or null"
        raise TypeError(msg)
    return raw


def _optional_int(value: dict[str, Any], key: str) -> int | None:
    raw = value.get(key)
    if raw is not None and (not isinstance(raw, int) or isinstance(raw, bool)):
        msg = f"diagnostic {key} must be an integer or null"
        raise TypeError(msg)
    return raw


def _optional_object(value: dict[str, Any], key: str) -> dict[str, Any] | None:
    raw = value.get(key)
    if raw is not None and not isinstance(raw, dict):
        msg = f"diagnostic {key} must be an object or null"
        raise TypeError(msg)
    return raw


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
    witness: dict[str, Any] | None = None
    details: dict[str, Any] | None = None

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
        if self.witness is not None:
            data["witness"] = self.witness
        if self.details is not None:
            data["details"] = self.details
        return data

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Diagnostic:
        """Parse and validate one diagnostic mapping."""
        code = value.get("code")
        message = value.get("message")
        if not isinstance(code, str) or not isinstance(message, str):
            msg = "diagnostic must have string code and message"
            raise TypeError(msg)
        severity = value.get("severity", "error")
        if not isinstance(severity, str):
            msg = "diagnostic severity must be a string"
            raise TypeError(msg)
        path = _optional_string(value, "path")
        line = _optional_int(value, "line")
        column = _optional_int(value, "column")
        function_id = _optional_string(value, "function_id")
        obligation_id = _optional_string(value, "obligation_id")
        witness = _optional_object(value, "witness")
        details = _optional_object(value, "details")
        return cls(
            code=code,
            message=message,
            severity=severity,
            path=path,
            line=line,
            column=column,
            function_id=function_id,
            obligation_id=obligation_id,
            witness=witness,
            details=details,
        )

    def sort_key(self) -> tuple[str, str, int, int, str]:
        """Return the deterministic ordering key for diagnostics."""
        return (
            self.path or "",
            self.code,
            self.line or 0,
            self.column or 0,
            self.message,
        )
