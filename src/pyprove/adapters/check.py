"""Validate an external adapter executable against pyprove-adapter/1."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pyprove.errors import ProtocolError, PyproveError
from pyprove.protocol import AdapterDescriptor, describe_adapter

if TYPE_CHECKING:
    from collections.abc import Sequence

ADAPTER_CHECK_SCHEMA = "pyprove.adapter-check.v1"
ADAPTER_CHECK_CODE = "PYPROVE-ADAPTER-CHECK"
ADAPTER_CHECK_TIMEOUT_MS = 30_000


def _validate_command(command: Sequence[str]) -> None:
    if not command or not command[0].strip():
        msg = "adapter check requires COMMAND [ARGS...]"
        raise ProtocolError(msg, code=ADAPTER_CHECK_CODE)


def _validate_identity(descriptor: AdapterDescriptor) -> None:
    if not descriptor.adapter_id.strip() or not descriptor.adapter_version.strip():
        msg = "describe.adapter id and version must be non-empty strings"
        raise ProtocolError(msg, code=ADAPTER_CHECK_CODE)


def _describe(command: tuple[str, ...]) -> AdapterDescriptor:
    try:
        return describe_adapter(command, Path.cwd(), timeout_ms=ADAPTER_CHECK_TIMEOUT_MS)
    except PyproveError as exc:
        msg = f"adapter check failed [{exc.code}]: {exc}"
        raise ProtocolError(msg, code=ADAPTER_CHECK_CODE) from exc


def _render_json(descriptor: AdapterDescriptor) -> str:
    payload: dict[str, Any] = {"schema": ADAPTER_CHECK_SCHEMA, "ok": True, **descriptor.to_dict()}
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"


def run_adapter_check(command: Sequence[str], *, fmt: str = "human") -> int:
    """Validate one adapter describe exchange and report the result."""
    _validate_command(command)
    descriptor = _describe(tuple(command))
    _validate_identity(descriptor)
    if fmt == "json":
        text = _render_json(descriptor)
    else:
        text = f"adapter ok: {descriptor.adapter_id} {descriptor.adapter_version}\n"
    sys.stdout.write(text)
    return 0
