from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyprove.diagnostics import Diagnostic
from pyprove.errors import ConfigError, ProtocolError
from pyprove.models import FunctionRecord
from pyprove.status import Evidence, GuaranteeScope, Status, downgrade_status, parse_status

PROTOCOL_ID = "pyprove-adapter/1"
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
)


@dataclass(frozen=True, slots=True)
class BackendInfo:
    id: str
    version: str
    proof_strength: str
    solver_id: str | None = None
    solver_version: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "version": self.version,
            "proof_strength": self.proof_strength,
            "solver": None if self.solver_id is None else {"id": self.solver_id, "version": self.solver_version},
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> BackendInfo:
        solver = raw.get("solver")
        if not isinstance(raw.get("id"), str) or not isinstance(raw.get("version"), str):
            raise ProtocolError("backend id and version must be strings")
        strength = raw.get("proof_strength")
        if strength not in _STRENGTHS:
            raise ProtocolError(f"invalid backend proof_strength: {strength!r}")
        solver_id = None
        solver_version = None
        if solver is not None:
            if (
                not isinstance(solver, dict)
                or not isinstance(solver.get("id"), str)
                or not isinstance(solver.get("version"), str)
            ):
                raise ProtocolError("backend solver must have string id and version")
            solver_id = solver["id"]
            solver_version = solver["version"]
        return cls(
            id=raw["id"],
            version=raw["version"],
            proof_strength=strength,
            solver_id=solver_id,
            solver_version=solver_version,
        )


@dataclass(frozen=True, slots=True)
class AdapterDescriptor:
    adapter_id: str
    adapter_version: str
    backends: tuple[BackendInfo, ...]
    capabilities: dict[str, Any]

    def backend(self, backend_id: str) -> BackendInfo:
        for backend in self.backends:
            if backend.id == backend_id:
                return backend
        raise ProtocolError(f"adapter does not declare backend {backend_id!r}")

    def capability(self, key: str) -> Any:
        return self.capabilities.get(key)

    def to_dict(self) -> dict[str, Any]:
        return {
            "adapter": {"id": self.adapter_id, "version": self.adapter_version},
            "backends": [backend.to_dict() for backend in self.backends],
            "capabilities": self.capabilities,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> AdapterDescriptor:
        adapter = raw.get("adapter")
        if (
            not isinstance(adapter, dict)
            or not isinstance(adapter.get("id"), str)
            or not isinstance(adapter.get("version"), str)
        ):
            raise ProtocolError("describe.adapter must have string id and version")
        backends_raw = raw.get("backends")
        if not isinstance(backends_raw, list) or not backends_raw:
            raise ProtocolError("describe.backends must be a non-empty list")
        backends = tuple(BackendInfo.from_dict(item) for item in backends_raw if isinstance(item, dict))
        if len(backends) != len(backends_raw):
            raise ProtocolError("describe.backends entries must be objects")
        capabilities = raw.get("capabilities")
        if not isinstance(capabilities, dict):
            raise ProtocolError("describe.capabilities must be an object")
        for key in _REQUIRED_CAPS:
            if key not in capabilities:
                raise ProtocolError(f"describe.capabilities missing {key!r}")
        if not isinstance(capabilities["contract_features"], list) or not all(
            isinstance(item, str) for item in capabilities["contract_features"]
        ):
            raise ProtocolError("capabilities.contract_features must be a list of strings")
        if not isinstance(capabilities["item_kinds"], list) or not all(
            isinstance(item, str) for item in capabilities["item_kinds"]
        ):
            raise ProtocolError("capabilities.item_kinds must be a list of strings")
        strength = capabilities["proof_strength"]
        if not isinstance(strength, dict) or strength.get("contract") not in _STRENGTHS:
            raise ProtocolError("capabilities.proof_strength.contract is invalid")
        for key in ("reports_assumptions", "reports_trusted_items", "modular_callee_contracts", "supports_fresh"):
            if not isinstance(capabilities[key], bool):
                raise ProtocolError(f"capabilities.{key} must be a boolean")
        if not isinstance(capabilities["translation_id"], str):
            raise ProtocolError("capabilities.translation_id must be a string")
        return cls(
            adapter_id=adapter["id"],
            adapter_version=adapter["version"],
            backends=backends,
            capabilities=capabilities,
        )


def expand_command(command: tuple[str, ...], root: Path) -> list[str]:
    expanded: list[str] = []
    for index, item in enumerate(command):
        value = item.replace("{python}", sys.executable).replace("{root}", str(root))
        if index == 0 and value in {"python", "python3"}:
            value = sys.executable
        expanded.append(value)
    return expanded


def _json_lines(requests: list[dict[str, Any]]) -> str:
    return "".join(json.dumps(request, sort_keys=True, separators=(",", ":")) + "\n" for request in requests)


def run_adapter_requests(
    command: tuple[str, ...],
    root: Path,
    requests: list[dict[str, Any]],
    *,
    timeout_ms: int,
    env: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    expanded = expand_command(command, root)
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
        raise ConfigError(f"adapter executable not found: {expanded[0]!r}", code="PYPROVE-ADAPTER-001") from exc
    except subprocess.TimeoutExpired as exc:
        raise ProtocolError(f"adapter timed out after {timeout_ms} ms", code="PYPROVE-PROTOCOL-TIMEOUT") from exc
    except OSError as exc:
        raise ConfigError(f"cannot launch adapter: {exc}", code="PYPROVE-ADAPTER-001") from exc
    if completed.returncode != 0:
        raise ProtocolError(
            f"adapter exited with {completed.returncode}: {completed.stderr.strip()[:500]}",
            code="PYPROVE-PROTOCOL-EXIT",
        )
    responses: dict[int, dict[str, Any]] = {}
    for line in completed.stdout.splitlines():
        if not line.strip():
            continue
        try:
            frame = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ProtocolError(
                f"adapter stdout is not JSON Lines: {line[:200]!r}", code="PYPROVE-PROTOCOL-FRAME"
            ) from exc
        if not isinstance(frame, dict):
            raise ProtocolError("adapter frame must be a JSON object", code="PYPROVE-PROTOCOL-FRAME")
        if "event" in frame and "result" not in frame and "error" not in frame:
            continue
        request_id = frame.get("id")
        if not isinstance(request_id, int):
            raise ProtocolError("adapter frame is missing an integer id", code="PYPROVE-PROTOCOL-FRAME")
        if request_id in responses:
            raise ProtocolError(f"duplicate adapter response id {request_id}", code="PYPROVE-PROTOCOL-DUPLICATE")
        if frame.get("protocol") != PROTOCOL_ID:
            raise ProtocolError(f"unexpected protocol {frame.get('protocol')!r}", code="PYPROVE-PROTOCOL-VERSION")
        if "error" in frame:
            detail = frame.get("error")
            raise ProtocolError(f"adapter reported error: {detail!r}", code="PYPROVE-PROTOCOL-ERROR")
        if "result" not in frame or not isinstance(frame["result"], dict):
            raise ProtocolError("adapter response has no result object", code="PYPROVE-PROTOCOL-FRAME")
        responses[request_id] = frame["result"]
    missing = [request["id"] for request in requests if request["id"] not in responses]
    if missing:
        raise ProtocolError(f"adapter returned no response for ids {missing}", code="PYPROVE-PROTOCOL-MISSING")
    return [responses[request["id"]] for request in requests]


def describe_adapter(command: tuple[str, ...], root: Path, *, timeout_ms: int) -> AdapterDescriptor:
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


def parse_verify_result(
    result: dict[str, Any],
    obligations: list[FunctionRecord],
    descriptor: AdapterDescriptor,
    backend_id: str,
    options: dict[str, Any],
) -> list[Evidence]:
    raw_results = result.get("results")
    if not isinstance(raw_results, list):
        raise ProtocolError("verify result must contain a results list", code="PYPROVE-PROTOCOL-RESULT")
    backend_info = descriptor.backend(backend_id)
    by_id: dict[str, dict[str, Any]] = {}
    for raw in raw_results:
        if not isinstance(raw, dict) or not isinstance(raw.get("obligation_id"), str):
            raise ProtocolError("verify result entry is missing obligation_id", code="PYPROVE-PROTOCOL-RESULT")
        obligation_id = raw["obligation_id"]
        if obligation_id in by_id:
            raise ProtocolError(f"duplicate obligation result {obligation_id!r}", code="PYPROVE-PROTOCOL-RESULT")
        by_id[obligation_id] = raw
    expected = {record.obligation_id: record for record in obligations}
    if set(by_id) != set(expected):
        raise ProtocolError("verify result ids do not match requested obligations", code="PYPROVE-PROTOCOL-RESULT")
    evidences: list[Evidence] = []
    for record in obligations:
        raw = by_id[record.obligation_id]
        if raw.get("contract_digest") != record.bundle_digest:
            raise ProtocolError(
                f"contract digest mismatch for {record.obligation_id}",
                code="PYPROVE-PROTOCOL-DIGEST",
            )
        raw_contract_ids = raw.get("contract_ids")
        if isinstance(raw_contract_ids, list) and tuple(raw_contract_ids) != record.contract_ids():
            raise ProtocolError(
                f"contract ids mismatch for {record.obligation_id}",
                code="PYPROVE-PROTOCOL-CONTRACT",
            )
        try:
            status = parse_status(str(raw.get("status")))
        except ValueError as exc:
            raise ProtocolError(str(exc), code="PYPROVE-PROTOCOL-STATUS") from exc
        scope = GuaranteeScope.from_dict(raw.get("guarantee_scope"))
        if raw.get("guarantee_scope") is not None and scope is None:
            raise ProtocolError("malformed guarantee_scope", code="PYPROVE-PROTOCOL-SCOPE")
        bounds = raw.get("bounds")
        if bounds is not None and not isinstance(bounds, dict):
            raise ProtocolError("bounds must be an object or null", code="PYPROVE-PROTOCOL-BOUNDS")
        assumptions_raw = raw.get("assumptions", [])
        trusted_raw = raw.get("trusted_items", [])
        if not isinstance(assumptions_raw, list) or not all(isinstance(item, str) for item in assumptions_raw):
            raise ProtocolError("assumptions must be a list of strings", code="PYPROVE-PROTOCOL-ASSUMPTIONS")
        if not isinstance(trusted_raw, list) or not all(isinstance(item, str) for item in trusted_raw):
            raise ProtocolError("trusted_items must be a list of strings", code="PYPROVE-PROTOCOL-TRUSTED")
        if status is Status.PROVED and not descriptor.capability("reports_assumptions"):
            raise ProtocolError(
                "adapter declares proved without assumption reporting", code="PYPROVE-PROTOCOL-CAPABILITY"
            )
        if status is Status.PROVED and not descriptor.capability("reports_trusted_items"):
            raise ProtocolError(
                "adapter declares proved without trusted-item reporting", code="PYPROVE-PROTOCOL-CAPABILITY"
            )
        diagnostics: list[Diagnostic] = []
        for item in raw.get("diagnostics", []):
            if not isinstance(item, dict) or not isinstance(item.get("message"), str):
                raise ProtocolError("diagnostic must be an object with a message", code="PYPROVE-PROTOCOL-DIAGNOSTIC")
            diagnostics.append(
                Diagnostic(
                    code=str(item.get("code", "PYPROVE-ADAPTER-DIAG")),
                    message=item["message"],
                    severity=str(item.get("severity", "error")),
                    path=item.get("path"),
                    line=item.get("line"),
                    column=item.get("column"),
                    obligation_id=record.obligation_id,
                )
            )
        downgraded = downgrade_status(
            status=status,
            proof_strength=backend_info.proof_strength,
            scope=scope,
            bounds=bounds,
            assumptions=tuple(assumptions_raw),
            trusted_items=tuple(trusted_raw),
        )
        evidences.append(
            Evidence(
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
                assumptions=tuple(assumptions_raw),
                trusted_items=tuple(trusted_raw),
                diagnostics=tuple(diagnostics),
                provenance="fresh",
                item_path=record.item_path,
                options=options,
            )
        )
    return evidences
