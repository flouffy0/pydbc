from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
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
TOUCHSTONE = ("{python}", str(ROOT / "adapters" / "touchstone" / "pydbc_adapter_touchstone.py"))
NAGINI = ("{python}", str(ROOT / "adapters" / "nagini" / "pydbc_adapter_nagini.py"))
DIVISION_SOURCE = (
    "from pydbc import ensures, requires\n\n"
    "@requires('x >= 0')\n"
    "@ensures('result >= 0')\n"
    "def half(x: int) -> int:\n"
    "    return x // 2\n"
)
FLOAT_SOURCE = (
    "from pydbc import ensures, requires\n\n"
    "@requires('x >= 0.0')\n"
    "@ensures('result >= x')\n"
    "def twice(x: float) -> float:\n"
    "    return x + x\n"
)
OLD_SOURCE = (
    "from pydbc import ensures, requires\n\n"
    "@requires('x >= 0')\n"
    "@ensures('result > old(x)')\n"
    "def increment(x: int) -> int:\n"
    "    return x + 1\n"
)
MIN_MAX_SOURCE = (
    "from pydbc import ensures, requires\n\n"
    "@requires('x >= 0')\n"
    "@ensures('result >= 0')\n"
    "@ensures('result <= 10')\n"
    "def clamp(x: int) -> int:\n"
    "    return min(max(x, 0), 10)\n"
)
STRING_SOURCE = (
    "from pydbc import ensures, requires\n\n"
    "@requires('x == \"a\"')\n"
    "@ensures('result == \"ab\"')\n"
    "def append_b(x: str) -> str:\n"
    '    return x + "b"\n'
)


def _setup(
    tmp_path: Path, command: tuple[str, ...], options: dict[str, Any], *, source: str = SOURCE
) -> tuple[AdapterDescriptor, FunctionRecord, tuple[Evidence, ...], dict[str, Any]]:
    root = write_project(tmp_path, source)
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


def test_touchstone_excludes_strings_without_invoking_tool(tmp_path: Path) -> None:
    marker = tmp_path / "invoked"
    tool = tmp_path / "fake_touchstone.py"
    tool.write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('called')\nprint('{{\"status\": \"PROVED\"}}')\n",
        encoding="utf-8",
    )
    _descriptor, _record, evidences, _raw = _setup(
        tmp_path, TOUCHSTONE, {"touchstone_command": ["{python}", str(tool)]}, source=STRING_SOURCE
    )
    assert evidences[0].status.value == "unsupported"
    assert evidences[0].diagnostics[0].code == "TOUCHSTONE-STRING"
    assert not marker.exists()


@pytest.mark.parametrize(
    ("source", "expected_floats"),
    [
        pytest.param(OLD_SOURCE, "none", id="old"),
        pytest.param(DIVISION_SOURCE, "none", id="division"),
        pytest.param(FLOAT_SOURCE, "ieee754", id="float"),
    ],
)
def test_touchstone_proves_old_arithmetic_and_float_scope(tmp_path: Path, source: str, expected_floats: str) -> None:
    tool = tmp_path / "fake_touchstone_ok.py"
    tool.write_text('print(\'{"status": "PROVED"}\')\n', encoding="utf-8")
    _descriptor, _record, evidences, _raw = _setup(
        tmp_path, TOUCHSTONE, {"touchstone_command": ["{python}", str(tool)]}, source=source
    )
    assert evidences[0].status.value == "proved"
    assert evidences[0].guarantee_scope is not None
    assert evidences[0].guarantee_scope.is_complete()
    assert evidences[0].guarantee_scope.floats == expected_floats


def test_touchstone_proved_reports_complete_scope(tmp_path: Path) -> None:
    tool = tmp_path / "fake_touchstone_ok.py"
    tool.write_text('print(\'{"status": "PROVED"}\')\n', encoding="utf-8")
    source = (
        "from pydbc import ensures, requires\n\n"
        "@requires('x >= 0')\n"
        "@ensures('result >= x')\n"
        "def double(x: int) -> int:\n"
        "    return 2 * x\n"
    )
    root = write_project(tmp_path, source)
    manifest = build_manifest(extract_project(root))
    record = manifest.obligations[0]
    descriptor = describe_adapter(TOUCHSTONE, root, timeout_ms=5000)
    request = build_verify_request(
        [record],
        root=root,
        options={"touchstone_command": ["{python}", str(tool)]},
        fresh=True,
        run_dir=tmp_path / "run",
    )
    raw = run_adapter_requests(TOUCHSTONE, root, [request], timeout_ms=5000)[0]
    evidences = parse_verify_result(raw, [record], descriptor, "touchstone", {})
    assert evidences[0].status.value == "proved"
    assert evidences[0].guarantee_scope is not None
    assert evidences[0].guarantee_scope.termination == "proved"
    assert evidences[0].guarantee_scope.environment == "closed"
    assert evidences[0].guarantee_scope.floats == "none"


@pytest.mark.parametrize(
    ("source", "expected_code"),
    [
        (DIVISION_SOURCE, "NAGINI-ARITHMETIC"),
        (FLOAT_SOURCE, "NAGINI-FLOAT"),
        (STRING_SOURCE, "NAGINI-STRING"),
        (MIN_MAX_SOURCE, "NAGINI-BUILTIN"),
    ],
)
def test_nagini_excludes_unsafe_proved_subset(tmp_path: Path, source: str, expected_code: str) -> None:
    marker = tmp_path / "invoked"
    tool = tmp_path / "fake_nagini.py"
    tool.write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('called')\nprint('Verification successful')\n",
        encoding="utf-8",
    )
    _descriptor, _record, evidences, _raw = _setup(
        tmp_path, NAGINI, {"nagini_command": ["{python}", str(tool)]}, source=source
    )
    assert evidences[0].status.value == "unsupported"
    assert evidences[0].diagnostics[0].code == expected_code
    assert not marker.exists()
