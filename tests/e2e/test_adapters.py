from __future__ import annotations

from pathlib import Path
from typing import Any

from tests.conftest import write_project

from pydbc.extract import extract_project
from pydbc.manifest import build_manifest
from pydbc.models import FunctionRecord
from pydbc.protocol import (
    AdapterDescriptor,
    build_verify_request,
    describe_adapter,
    parse_verify_result,
    run_adapter_requests,
)
from pydbc.status import Evidence

SOURCE = "from pydbc import ensures, requires\n\n@requires('x >= 0')\n@ensures('result >= 0')\ndef double(x: int) -> int:\n    return 2 * x\n"
ROOT = Path(__file__).resolve().parents[2]
CROSSHAIR = ("{python}", str(ROOT / "adapters" / "crosshair" / "pydbc_adapter_crosshair.py"))
ESBMC = ("{python}", str(ROOT / "adapters" / "esbmc" / "pydbc_adapter_esbmc.py"))


def _setup(
    tmp_path: Path, command: tuple[str, ...], options: dict[str, Any]
) -> tuple[AdapterDescriptor, FunctionRecord, tuple[Evidence, ...], dict[str, Any]]:
    root = write_project(tmp_path, SOURCE)
    manifest = build_manifest(extract_project(root))
    record = manifest.obligations[0]
    descriptor = describe_adapter(command, root, timeout_ms=5000)
    request = build_verify_request([record], root=root, options=options, fresh=True, run_dir=tmp_path / "run")
    raw = run_adapter_requests(command, root, [request], timeout_ms=5000)[0]
    evidences = parse_verify_result(raw, [record], descriptor, descriptor.backends[0].id, options)
    return descriptor, record, tuple(evidences), raw


def test_crosshair_no_counterexample_is_unknown_not_proved(tmp_path: Path) -> None:
    tool = tmp_path / "fake_ok.py"
    tool.write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
    descriptor, _record, evidences, _raw = _setup(tmp_path, CROSSHAIR, {"crosshair_command": ["{python}", str(tool)]})
    assert descriptor.backends[0].id == "crosshair"
    assert evidences[0].status.value == "unknown"
    assert evidences[0].status.value != "proved"


def test_crosshair_counterexample_maps_to_failed(tmp_path: Path) -> None:
    tool = tmp_path / "fake_fail.py"
    tool.write_text("import sys\nprint('when calling double(x = -1)')\nsys.exit(1)\n", encoding="utf-8")
    _descriptor, _record, evidences, _raw = _setup(tmp_path, CROSSHAIR, {"crosshair_command": ["{python}", str(tool)]})
    assert evidences[0].status.value == "failed"
    assert "when calling" in evidences[0].diagnostics[0].message


def test_esbmc_success_is_bounded_with_explicit_bounds(tmp_path: Path) -> None:
    tool = tmp_path / "fake_esbmc.py"
    tool.write_text("print('VERIFICATION SUCCESSFUL')\n", encoding="utf-8")
    _descriptor, _record, evidences, _raw = _setup(
        tmp_path, ESBMC, {"esbmc_command": ["{python}", str(tool)], "unwind": 4}
    )
    assert evidences[0].status.value == "bounded_proved"
    assert evidences[0].bounds == {"unwind": 4, "integer_ir": True}
    assert evidences[0].status.value != "proved"


def test_esbmc_violation_is_failed(tmp_path: Path) -> None:
    tool = tmp_path / "fake_esbmc_bad.py"
    tool.write_text("import sys\nprint('VERIFICATION FAILED')\nsys.exit(1)\n", encoding="utf-8")
    _descriptor, _record, evidences, _raw = _setup(tmp_path, ESBMC, {"esbmc_command": ["{python}", str(tool)]})
    assert evidences[0].status.value == "failed"
    assert evidences[0].diagnostics[0].code == "ESBMC-COUNTEREXAMPLE"


def test_esbmc_missing_tool_is_error(tmp_path: Path) -> None:
    _descriptor, _record, evidences, _raw = _setup(tmp_path, ESBMC, {"esbmc_command": ["/no/such/esbmc"]})
    assert evidences[0].status.value == "error"
