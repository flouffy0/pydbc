"""Adapter descriptor and verify protocol parsing and subprocess transport."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pyprove.diagnostics import Diagnostic
from pyprove.errors import ConfigError, ProtocolError
from pyprove.status import Evidence, GuaranteeScope, Status, downgrade_status, parse_status

if TYPE_CHECKING:
    from pathlib import Path

    from pyprove.models import FunctionRecord

PROTOCOL_ID = "pyprove-adapter/1"
MAX_ADAPTER_FRAME_BYTES = 8_388_608
_STRENGTHS = frozenset({"unbounded", "bounded", "runtime", "none"})
_REQUIRED_CAPS = (
    "contract_features",
    "item_kinds",
    "proof_strength",
    "reports_assumptions",
    "reports_trusted_items",
    "modular_callee_contracts",
    "translation_id",
    "supports_fresh",
    "v2_features",
)


@dataclass(frozen=True, slots=True)
class BackendInfo:
    """Declared adapter backend identity and proof strength."""

    id: str
    version: str
    proof_strength: str
    solver_id: str | None = None
    solver_version: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable backend declaration."""
        return {
            "id": self.id,
            "version": self.version,
            "proof_strength": self.proof_strength,
            "solver": None if self.solver_id is None else {"id": self.solver_id, "version": self.solver_version},
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> BackendInfo:
        """Validate and build backend information from a descriptor mapping."""
        solver = raw.get("solver")
        if not isinstance(raw.get("id"), str) or not isinstance(raw.get("version"), str):
            msg = "backend id and version must be strings"
            raise ProtocolError(msg)
        strength = raw.get("proof_strength")
        if strength not in _STRENGTHS:
            msg = f"invalid backend proof_strength: {strength!r}"
            raise ProtocolError(msg)
        solver_id = None
        solver_version = None
        if solver is not None:
            if (
                not isinstance(solver, dict)
                or not isinstance(solver.get("id"), str)
                or not isinstance(solver.get("version"), str)
            ):
                msg = "backend solver must have string id and version"
                raise ProtocolError(msg)
            solver_id = solver["id"]
            solver_version = solver["version"]
        return cls(
            id=raw["id"],
            version=raw["version"],
            proof_strength=strength,
            solver_id=solver_id,
            solver_version=solver_version,
        )


def _adapter_identity(raw: dict[str, Any]) -> tuple[str, str]:
    adapter = raw.get("adapter")
    if not isinstance(adapter, dict):
        msg = "describe.adapter must have string id and version"
        raise ProtocolError(msg)
    adapter_id = adapter.get("id")
    adapter_version = adapter.get("version")
    if not isinstance(adapter_id, str) or not isinstance(adapter_version, str):
        msg = "describe.adapter must have string id and version"
        raise ProtocolError(msg)
    return adapter_id, adapter_version


def _descriptor_backends(raw: dict[str, Any]) -> tuple[BackendInfo, ...]:
    backends_raw = raw.get("backends")
    if not isinstance(backends_raw, list) or not backends_raw:
        msg = "describe.backends must be a non-empty list"
        raise ProtocolError(msg)
    backends = tuple(BackendInfo.from_dict(item) for item in backends_raw if isinstance(item, dict))
    if len(backends) != len(backends_raw):
        msg = "describe.backends entries must be objects"
        raise ProtocolError(msg)
    return backends


def _validate_string_list(capabilities: dict[str, Any], key: str, message: str) -> None:
    value = capabilities[key]
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ProtocolError(message)


def _validate_capabilities(raw: dict[str, Any]) -> dict[str, Any]:
    capabilities = raw.get("capabilities")
    if not isinstance(capabilities, dict):
        msg = "describe.capabilities must be an object"
        raise ProtocolError(msg)
    for key in _REQUIRED_CAPS:
        if key not in capabilities:
            msg = f"describe.capabilities missing {key!r}"
            raise ProtocolError(msg)
    _validate_string_list(capabilities, "contract_features", "capabilities.contract_features must be a list of strings")
    _validate_string_list(capabilities, "item_kinds", "capabilities.item_kinds must be a list of strings")
    _validate_string_list(capabilities, "v2_features", "capabilities.v2_features must be a list of strings")
    strength = capabilities["proof_strength"]
    if not isinstance(strength, dict) or strength.get("contract") not in _STRENGTHS:
        msg = "capabilities.proof_strength.contract is invalid"
        raise ProtocolError(msg)
    for key in ("reports_assumptions", "reports_trusted_items", "modular_callee_contracts", "supports_fresh"):
        if not isinstance(capabilities[key], bool):
            msg = f"capabilities.{key} must be a boolean"
            raise ProtocolError(msg)
    if not isinstance(capabilities["translation_id"], str):
        msg = "capabilities.translation_id must be a string"
        raise ProtocolError(msg)
    return capabilities


@dataclass(frozen=True, slots=True)
class AdapterDescriptor:
    """Validated pyprove-adapter/1 describe response."""

    adapter_id: str
    adapter_version: str
    backends: tuple[BackendInfo, ...]
    capabilities: dict[str, Any]

    def backend(self, backend_id: str) -> BackendInfo:
        """Return the declared backend with the given id or raise ProtocolError."""
        for backend in self.backends:
            if backend.id == backend_id:
                return backend
        msg = f"adapter does not declare backend {backend_id!r}"
        raise ProtocolError(msg)

    def capability(self, key: str) -> Any:  # noqa: ANN401 - capabilities carry heterogeneous JSON values
        """Return one advertised adapter capability value."""
        return self.capabilities.get(key)

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable descriptor mapping."""
        return {
            "adapter": {"id": self.adapter_id, "version": self.adapter_version},
            "backends": [backend.to_dict() for backend in self.backends],
            "capabilities": self.capabilities,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> AdapterDescriptor:
        """Validate and build an adapter descriptor from raw JSON data."""
        adapter_id, adapter_version = _adapter_identity(raw)
        return cls(
            adapter_id=adapter_id,
            adapter_version=adapter_version,
            backends=_descriptor_backends(raw),
            capabilities=_validate_capabilities(raw),
        )


def expand_command(command: tuple[str, ...], root: Path) -> list[str]:
    """Resolve python and root placeholders in an adapter command tuple."""
    expanded: list[str] = []
    for index, item in enumerate(command):
        value = item.replace("{python}", sys.executable).replace("{root}", str(root))
        if index == 0 and value in {"python", "python3"}:
            value = sys.executable
        expanded.append(value)
    return expanded


def _json_lines(requests: list[dict[str, Any]]) -> str:
    return "".join(json.dumps(request, sort_keys=True, separators=(",", ":")) + "\n" for request in requests)


def _invoke_adapter(
    expanded: list[str],
    requests: list[dict[str, Any]],
    root: Path,
    timeout_ms: int,
    env: dict[str, str] | None,
) -> subprocess.CompletedProcess[str]:
    try:
        completed = subprocess.run(  # noqa: S603 - adapter commands are explicit project configuration
            expanded,
            input=_json_lines(requests),
            text=True,
            capture_output=True,
            cwd=root,
            timeout=timeout_ms / 1000.0,
            check=False,
            env=env,
        )
    except FileNotFoundError as exc:
        msg = f"adapter executable not found: {expanded[0]!r}"
        raise ConfigError(msg, code="PYPROVE-ADAPTER-001") from exc
    except subprocess.TimeoutExpired as exc:
        msg = f"adapter timed out after {timeout_ms} ms"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-TIMEOUT") from exc
    except OSError as exc:
        msg = f"cannot launch adapter: {exc}"
        raise ConfigError(msg, code="PYPROVE-ADAPTER-001") from exc
    if completed.returncode != 0:
        msg = f"adapter exited with {completed.returncode}: {completed.stderr.strip()[:500]}"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-EXIT")
    return completed


def _store_adapter_frame(line: str, responses: dict[int, dict[str, Any]]) -> None:
    try:
        frame = json.loads(line)
    except json.JSONDecodeError as exc:
        msg = f"adapter stdout is not JSON Lines: {line[:200]!r}"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-FRAME") from exc
    if not isinstance(frame, dict):
        msg = "adapter frame must be a JSON object"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-FRAME")
    if "event" in frame and "result" not in frame and "error" not in frame:
        return
    request_id = frame.get("id")
    if not isinstance(request_id, int):
        msg = "adapter frame is missing an integer id"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-FRAME")
    if request_id in responses:
        msg = f"duplicate adapter response id {request_id}"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-DUPLICATE")
    if frame.get("protocol") != PROTOCOL_ID:
        msg = f"unexpected protocol {frame.get('protocol')!r}"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-VERSION")
    if "error" in frame:
        detail = frame.get("error")
        msg = f"adapter reported error: {detail!r}"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-ERROR")
    result = frame.get("result")
    if not isinstance(result, dict):
        msg = "adapter response has no result object"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-FRAME")
    responses[request_id] = result


def run_adapter_requests(
    command: tuple[str, ...],
    root: Path,
    requests: list[dict[str, Any]],
    *,
    timeout_ms: int,
    env: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Send JSON Lines requests to an adapter and validate every response."""
    expanded = expand_command(command, root)
    completed = _invoke_adapter(expanded, requests, root, timeout_ms, env)
    responses: dict[int, dict[str, Any]] = {}
    for line in completed.stdout.splitlines():
        if line.strip():
            size = len(line.encode("utf-8"))
            if size > MAX_ADAPTER_FRAME_BYTES:
                msg = f"adapter frame is {size} bytes, exceeding limit of {MAX_ADAPTER_FRAME_BYTES} bytes"
                raise ProtocolError(msg, code="PYPROVE-PROTOCOL-FRAME")
            _store_adapter_frame(line, responses)
    missing = [request["id"] for request in requests if request["id"] not in responses]
    if missing:
        msg = f"adapter returned no response for ids {missing}"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-MISSING")
    return [responses[request["id"]] for request in requests]


def describe_adapter(command: tuple[str, ...], root: Path, *, timeout_ms: int) -> AdapterDescriptor:
    """Send the describe request and return the validated descriptor."""
    result = run_adapter_requests(
        command,
        root,
        [{"protocol": PROTOCOL_ID, "id": 1, "method": "describe", "params": {}}],
        timeout_ms=timeout_ms,
    )[0]
    return AdapterDescriptor.from_dict(result)


def build_verify_request(
    obligations: list[FunctionRecord],
    *,
    root: Path,
    options: dict[str, Any],
    fresh: bool,
    run_dir: Path,
) -> dict[str, Any]:
    """Build the verify request frame for the given obligations."""
    return {
        "protocol": PROTOCOL_ID,
        "id": 2,
        "method": "verify",
        "params": {
            "obligations": [record.obligation_dict() for record in obligations],
            "project_root": str(root),
            "target": sys.platform,
            "python_version": sys.version,
            "options": options,
            "fresh": fresh,
            "run_dir": str(run_dir),
        },
    }


def _index_verify_results(raw_results: list[Any]) -> dict[str, dict[str, Any]]:
    by_id: dict[str, dict[str, Any]] = {}
    for raw in raw_results:
        if not isinstance(raw, dict) or not isinstance(raw.get("obligation_id"), str):
            msg = "verify result entry is missing obligation_id"
            raise ProtocolError(msg, code="PYPROVE-PROTOCOL-RESULT")
        obligation_id = raw["obligation_id"]
        if obligation_id in by_id:
            msg = f"duplicate obligation result {obligation_id!r}"
            raise ProtocolError(msg, code="PYPROVE-PROTOCOL-RESULT")
        by_id[obligation_id] = raw
    return by_id


def _check_contract_identity(record: FunctionRecord, raw: dict[str, Any]) -> None:
    if raw.get("contract_digest") != record.bundle_digest:
        msg = f"contract digest mismatch for {record.obligation_id}"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-DIGEST")
    raw_contract_ids = raw.get("contract_ids")
    if isinstance(raw_contract_ids, list) and tuple(raw_contract_ids) != record.contract_ids():
        msg = f"contract ids mismatch for {record.obligation_id}"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-CONTRACT")


def _parse_scope_and_bounds(raw: dict[str, Any]) -> tuple[GuaranteeScope | None, dict[str, Any] | None]:
    raw_scope = raw.get("guarantee_scope")
    scope = GuaranteeScope.from_dict(raw_scope)
    if raw_scope is not None and scope is None:
        msg = "malformed guarantee_scope"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-SCOPE")
    bounds = raw.get("bounds")
    if bounds is not None and not isinstance(bounds, dict):
        msg = "bounds must be an object or null"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-BOUNDS")
    return scope, bounds


def _parse_string_list_field(raw: dict[str, Any], key: str, message: str) -> list[str]:
    value = raw.get(key, [])
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ProtocolError(message)
    return [item for item in value if isinstance(item, str)]


def _optional_diagnostic_string(item: dict[str, Any], key: str) -> str | None:
    raw = item.get(key)
    if raw is not None and not isinstance(raw, str):
        msg = f"diagnostic {key} must be a string or null"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-DIAGNOSTIC")
    return raw


def _optional_diagnostic_int(item: dict[str, Any], key: str) -> int | None:
    raw = item.get(key)
    if raw is not None and (not isinstance(raw, int) or isinstance(raw, bool)):
        msg = f"diagnostic {key} must be an integer or null"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-DIAGNOSTIC")
    return raw


def _optional_diagnostic_object(item: dict[str, Any], key: str) -> dict[str, Any] | None:
    raw = item.get(key)
    if raw is not None and not isinstance(raw, dict):
        msg = f"diagnostic {key} must be an object or null"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-DIAGNOSTIC")
    return None if raw is None else dict(raw)


def _parse_diagnostic(item: object, record: FunctionRecord) -> Diagnostic:
    if not isinstance(item, dict):
        msg = "diagnostic must be an object with a message"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-DIAGNOSTIC")
    message = item.get("message")
    if not isinstance(message, str):
        msg = "diagnostic must be an object with a message"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-DIAGNOSTIC")
    code = item.get("code", "PYPROVE-ADAPTER-DIAG")
    severity = item.get("severity", "error")
    if not isinstance(code, str) or not isinstance(severity, str):
        msg = "diagnostic code and severity must be strings"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-DIAGNOSTIC")
    path = _optional_diagnostic_string(item, "path")
    line = _optional_diagnostic_int(item, "line")
    column = _optional_diagnostic_int(item, "column")
    function_id = _optional_diagnostic_string(item, "function_id")
    raw_obligation = _optional_diagnostic_string(item, "obligation_id")
    if raw_obligation is not None and raw_obligation != record.obligation_id:
        msg = f"diagnostic obligation_id {raw_obligation!r} does not match {record.obligation_id!r}"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-DIAGNOSTIC")
    witness = _optional_diagnostic_object(item, "witness")
    details = _optional_diagnostic_object(item, "details")
    return Diagnostic(
        code=code,
        message=message,
        severity=severity,
        path=path or record.path,
        line=record.line if line is None else line,
        column=record.column if column is None else column,
        function_id=function_id or record.item_path,
        obligation_id=record.obligation_id,
        witness=witness,
        details=details,
    )


def _parse_diagnostics(raw: dict[str, Any], record: FunctionRecord) -> list[Diagnostic]:
    raw_diagnostics = raw.get("diagnostics", [])
    if not isinstance(raw_diagnostics, list):
        msg = "diagnostics must be a list"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-DIAGNOSTIC")
    return [_parse_diagnostic(item, record) for item in raw_diagnostics]


def _evidence_from_raw(
    record: FunctionRecord,
    raw: dict[str, Any],
    descriptor: AdapterDescriptor,
    backend_info: BackendInfo,
    options: dict[str, Any],
) -> Evidence:
    _check_contract_identity(record, raw)
    try:
        status = parse_status(str(raw.get("status")))
    except ValueError as exc:
        raise ProtocolError(str(exc), code="PYPROVE-PROTOCOL-STATUS") from exc
    scope, bounds = _parse_scope_and_bounds(raw)
    assumptions = _parse_string_list_field(raw, "assumptions", "assumptions must be a list of strings")
    trusted_items = _parse_string_list_field(raw, "trusted_items", "trusted_items must be a list of strings")
    if status is Status.PROVED and not descriptor.capability("reports_assumptions"):
        msg = "adapter declares proved without assumption reporting"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-CAPABILITY")
    if status is Status.PROVED and not descriptor.capability("reports_trusted_items"):
        msg = "adapter declares proved without trusted-item reporting"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-CAPABILITY")
    diagnostics = _parse_diagnostics(raw, record)
    downgraded = downgrade_status(
        status=status,
        proof_strength=backend_info.proof_strength,
        scope=scope,
        bounds=bounds,
        assumptions=tuple(assumptions),
        trusted_items=tuple(trusted_items),
    )
    return Evidence(
        obligation_id=record.obligation_id,
        contract_id=record.obligation_id,
        contract_ids=record.contract_ids(),
        contract_digest=record.bundle_digest,
        adapter_id=descriptor.adapter_id,
        adapter_version=descriptor.adapter_version,
        backend_id=backend_info.id,
        backend_version=backend_info.version,
        solver_id=backend_info.solver_id,
        solver_version=backend_info.solver_version,
        translation_id=str(descriptor.capability("translation_id")),
        status=downgraded,
        guarantee_scope=scope,
        bounds=bounds,
        assumptions=tuple(assumptions),
        trusted_items=tuple(trusted_items),
        diagnostics=tuple(diagnostics),
        provenance="fresh",
        item_path=record.item_path,
        options=options,
    )


def parse_verify_result(
    result: dict[str, Any],
    obligations: list[FunctionRecord],
    descriptor: AdapterDescriptor,
    backend_id: str,
    options: dict[str, Any],
) -> list[Evidence]:
    """Validate adapter results and construct downgraded evidence records."""
    raw_results = result.get("results")
    if not isinstance(raw_results, list):
        msg = "verify result must contain a results list"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-RESULT")
    backend_info = descriptor.backend(backend_id)
    by_id = _index_verify_results(raw_results)
    expected = {record.obligation_id: record for record in obligations}
    if set(by_id) != set(expected):
        msg = "verify result ids do not match requested obligations"
        raise ProtocolError(msg, code="PYPROVE-PROTOCOL-RESULT")
    return [
        _evidence_from_raw(record, by_id[record.obligation_id], descriptor, backend_info, options)
        for record in obligations
    ]
