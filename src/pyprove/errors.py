"""Stable pyprove error hierarchy with diagnostic codes and exit semantics."""

from __future__ import annotations


class PyproveError(Exception):
    """Base error with a stable code and process exit semantics."""

    def __init__(self, message: str, *, code: str = "PYPROVE-ERROR", exit_code: int = 2) -> None:
        """Store the message, diagnostic code and process exit code."""
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code


class ConfigError(PyproveError):
    """Configuration error with exit code 2."""

    def __init__(self, message: str, *, code: str = "PYPROVE-CONFIG-001") -> None:
        """Create a configuration error with an optional code override."""
        super().__init__(message, code=code, exit_code=2)


class ExtractionError(PyproveError):
    """Contract extraction error with exit code 2."""

    def __init__(self, message: str, *, code: str = "PYPROVE-EXTRACT-001") -> None:
        """Create an extraction error with an optional code override."""
        super().__init__(message, code=code, exit_code=2)


class PreflightError(PyproveError):
    """Preflight tool failure with exit code 2."""

    def __init__(self, message: str, *, code: str = "PYPROVE-PREFLIGHT-001") -> None:
        """Create a preflight error with an optional code override."""
        super().__init__(message, code=code, exit_code=2)


class ProtocolError(PyproveError):
    """Adapter protocol error with exit code 1."""

    def __init__(self, message: str, *, code: str = "PYPROVE-PROTOCOL-001") -> None:
        """Create a protocol error with an optional code override."""
        super().__init__(message, code=code, exit_code=1)


class ContractError(PyproveError):
    """Contract syntax or validation error with exit code 2."""

    def __init__(self, message: str, *, code: str = "PYPROVE-CONTRACT-001") -> None:
        """Create a contract error with an optional code override."""
        super().__init__(message, code=code, exit_code=2)
