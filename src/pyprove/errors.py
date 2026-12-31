from __future__ import annotations


class PyproveError(Exception):
    """Base error with a stable code and process exit semantics."""

    def __init__(self, message: str, *, code: str = "PYPROVE-ERROR", exit_code: int = 2) -> None:
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code


class ConfigError(PyproveError):
    def __init__(self, message: str, *, code: str = "PYPROVE-CONFIG-001") -> None:
        super().__init__(message, code=code, exit_code=2)


class ExtractionError(PyproveError):
    def __init__(self, message: str, *, code: str = "PYPROVE-EXTRACT-001") -> None:
        super().__init__(message, code=code, exit_code=2)


class PreflightError(PyproveError):
    def __init__(self, message: str, *, code: str = "PYPROVE-PREFLIGHT-001") -> None:
        super().__init__(message, code=code, exit_code=2)


class ProtocolError(PyproveError):
    def __init__(self, message: str, *, code: str = "PYPROVE-PROTOCOL-001") -> None:
        super().__init__(message, code=code, exit_code=1)


class ContractError(PyproveError):
    def __init__(self, message: str, *, code: str = "PYPROVE-CONTRACT-001") -> None:
        super().__init__(message, code=code, exit_code=2)
