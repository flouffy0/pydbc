"""Shared conformance checks for adapter executables."""

from __future__ import annotations

import tempfile
from pathlib import Path

from tests.conftest import write_project

from pyprove.errors import ProtocolError
from pyprove.extract import extract_project
from pyprove.manifest import build_manifest
from pyprove.protocol import (
    AdapterDescriptor,
    build_verify_request,
    describe_adapter,
    parse_verify_result,
    run_adapter_requests,
)

SOURCE = "from pyprove import pyprove, requires\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    return 2 * x\n"


def check_adapter(
    command: tuple[str, ...], root: Path, backend_id: str, options: dict[str, object] | None = None
) -> AdapterDescriptor:
    descriptor = describe_adapter(command, root, timeout_ms=5000)
    descriptor.backend(backend_id)
    manifest = build_manifest(extract_project(root))
    record = manifest.obligations[0]
    request = build_verify_request([record], root=root, options=options or {}, fresh=True, run_dir=tmp_run_dir())
    result = run_adapter_requests(command, root, [request], timeout_ms=5000)[0]
    evidences = parse_verify_result(result, [record], descriptor, backend_id, options or {})
    if evidences[0].status.value == "proved" and descriptor.backend(backend_id).proof_strength != "unbounded":
        msg = "adapter returned proved without unbounded proof strength"
        raise ProtocolError(msg)
    return descriptor


def tmp_run_dir() -> Path:
    return Path(tempfile.mkdtemp(prefix="pyprove-conformance-run-"))


def make_project(root: Path) -> Path:
    return write_project(root, SOURCE)
