from __future__ import annotations


class PydbcError(Exception):
    """Base error with a stable code and process exit semantics."""

    def __init__(self, message: str, *, code: str = "PYDBC-ERROR", exit_code: int = 2) -> None:
        super().__init__(message)
        self.code = code
        self.exit_code = exit_code


class ConfigError(PydbcError):
    def __init__(self, message: str, *, code: str = "PYDBC-CONFIG-001") -> None:
        super().__init__(message, code=code, exit_code=2)


class ExtractionError(PydbcError):
    def __init__(self, message: str, *, code: str = "PYDBC-EXTRACT-001") -> None:
        super().__init__(message, code=code, exit_code=2)


class PreflightError(PydbcError):
    def __init__(self, message: str, *, code: str = "PYDBC-PREFLIGHT-001") -> None:
        super().__init__(message, code=code, exit_code=2)


class ProtocolError(PydbcError):
    def __init__(self, message: str, *, code: str = "PYDBC-PROTOCOL-001") -> None:
        super().__init__(message, code=code, exit_code=1)


class ContractError(PydbcError):
    def __init__(self, message: str, *, code: str = "PYDBC-CONTRACT-001") -> None:
        super().__init__(message, code=code, exit_code=2)
