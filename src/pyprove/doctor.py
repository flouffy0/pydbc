"""Doctor checks for configuration, backend adapter descriptors and cache access."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyprove.config import Config, load_config
from pyprove.errors import PyproveError
from pyprove.protocol import describe_adapter, expand_command

DOCTOR_SCHEMA = "pyprove.doctor.v1"


@dataclass(frozen=True, slots=True)
class CheckResult:
    """One doctor check outcome."""

    name: str
    ok: bool
    message: str
    skipped: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Return the deterministic JSON mapping for this check."""
        status = "skip" if self.skipped else ("ok" if self.ok else "fail")
        return {"message": self.message, "name": self.name, "ok": self.ok, "status": status}


def _config_check(config: Config) -> CheckResult:
    return CheckResult(name="config", ok=True, message=f"loaded configuration for {config.root}")


def _backend_check(config: Config) -> CheckResult:
    backend = config.backend_config()
    return CheckResult(name="backend", ok=True, message=f"selected backend {backend.id!r}")


def _command_check(config: Config) -> CheckResult:
    backend = config.backend_config()
    expanded = expand_command(backend.command, config.root)
    return CheckResult(name="command", ok=True, message="expanded command: " + " ".join(expanded))


def _adapter_check(config: Config) -> CheckResult:
    backend = config.backend_config()
    timeout_ms = config.effective_timeout(backend.id)
    try:
        descriptor = describe_adapter(backend.command, config.root, timeout_ms=timeout_ms)
    except PyproveError as exc:
        return CheckResult(name="adapter", ok=False, message=f"describe failed: {exc}")
    try:
        info = descriptor.backend(backend.id)
    except PyproveError as exc:
        return CheckResult(name="adapter", ok=False, message=f"descriptor invalid: {exc}")
    message = (
        f"adapter {descriptor.adapter_id} {descriptor.adapter_version} declares backend "
        f"{info.id!r} version {info.version} proof_strength {info.proof_strength}"
    )
    return CheckResult(name="adapter", ok=True, message=message)


def _check_cache_writable(cache_dir: Path) -> CheckResult:
    if not cache_dir.exists():
        return CheckResult(name="cache", ok=True, message=f"cache directory not present: {cache_dir}", skipped=True)
    if not cache_dir.is_dir():
        return CheckResult(name="cache", ok=False, message=f"cache path is not a directory: {cache_dir}")
    try:
        fd, temporary = tempfile.mkstemp(prefix=".pyprove-doctor-", dir=cache_dir)
        os.close(fd)
        Path(temporary).unlink(missing_ok=True)
    except OSError as exc:
        return CheckResult(name="cache", ok=False, message=f"cache directory is not writable: {cache_dir}: {exc}")
    return CheckResult(name="cache", ok=True, message=f"cache directory writable: {cache_dir}")


def _render_human(checks: list[CheckResult], *, healthy: bool) -> str:
    lines = [f"doctor: {'healthy' if healthy else 'unhealthy'}"]
    for check in checks:
        status = "skip" if check.skipped else ("ok" if check.ok else "fail")
        lines.append(f"  {check.name}: {status} - {check.message}")
    return "\n".join(lines) + "\n"


def _render_json(checks: list[CheckResult], *, healthy: bool) -> str:
    payload = {
        "schema": DOCTOR_SCHEMA,
        "healthy": healthy,
        "checks": [check.to_dict() for check in checks],
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"


def run_doctor(root: str | Path, *, fmt: str = "human") -> int:
    """Run configuration, backend adapter and cache checks without proving anything."""
    config = load_config(root)
    config.backend_config()
    checks = [
        _config_check(config),
        _backend_check(config),
        _command_check(config),
        _adapter_check(config),
        _check_cache_writable(config.cache_dir),
    ]
    healthy = all(check.ok for check in checks)
    text = _render_json(checks, healthy=healthy) if fmt == "json" else _render_human(checks, healthy=healthy)
    sys.stdout.write(text)
    return 0 if healthy else 1
