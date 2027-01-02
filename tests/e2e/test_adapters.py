"""End-to-end adapter tests using fake proof tools."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from tests.conftest import write_project

from pyprove.extract import extract_project
from pyprove.manifest import build_manifest
from pyprove.protocol import (
    AdapterDescriptor,
    build_verify_request,
    describe_adapter,
    parse_verify_result,
    run_adapter_requests,
)

if TYPE_CHECKING:
    from pyprove.models import FunctionRecord
    from pyprove.status import Evidence

SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= 0)\n    return 2 * x\n"
ROOT = Path(__file__).resolve().parents[2]
CROSSHAIR = ("{python}", str(ROOT / "adapters" / "crosshair" / "pyprove_adapter_crosshair.py"))
ESBMC = ("{python}", str(ROOT / "adapters" / "esbmc" / "pyprove_adapter_esbmc.py"))
TOUCHSTONE = ("{python}", str(ROOT / "adapters" / "touchstone" / "pyprove_adapter_touchstone.py"))
NAGINI = ("{python}", str(ROOT / "adapters" / "nagini" / "pyprove_adapter_nagini.py"))
DIVISION_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef half(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= 0)\n    return x // 2\n"
MODULO_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef mod_two(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= 0)\n    ensures(lambda: result() < 2)\n    return x % 2\n"
NEGATIVE_DIVISOR_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef half(x: int) -> int:\n    requires(lambda: x == 7)\n    ensures(lambda: result() == -4)\n    return x // -2\n"
MODULO_NEGATIVE_DIVISOR_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef mod_neg(x: int) -> int:\n    requires(lambda: x == 7)\n    ensures(lambda: result() == -1)\n    return x % -2\n"
ZERO_DIVISOR_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef zero_div(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= 0)\n    return x // 0\n"
VARIABLE_DIVISOR_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef half(x: int, y: int) -> int:\n    requires(lambda: x >= 0)\n    requires(lambda: y > 0)\n    ensures(lambda: result() >= 0)\n    return x // y\n"
UNGUARDED_VARIABLE_DIVISOR_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef half(x: int, y: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= 0)\n    return x // y\n"
GUARDED_VARIABLE_MODULO_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef mod_variable(x: int, y: int) -> int:\n    requires(lambda: x == -7)\n    requires(lambda: y >= 1)\n    ensures(lambda: result() >= 0)\n    ensures(lambda: result() < y)\n    return x % y\n"
REBOUND_VARIABLE_DIVISOR_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef rebound(x: int, y: int) -> int:\n    requires(lambda: x == -7)\n    requires(lambda: y > 0)\n    ensures(lambda: result() == -7)\n    y = -1\n    return x // y\n"
TRUE_DIVISION_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef half(x: int) -> float:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= 0.0)\n    return x / 2\n"
MIN_ONE_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef smallest(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= 0)\n    return min(x)\n"
MIN_THREE_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef largest(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= 0)\n    return max(x, 1, 2)\n"
MIN_BOOL_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef pick(flag: bool) -> bool:\n    requires(lambda: flag)\n    ensures(lambda: result() == flag)\n    return min(flag, True)\n"
CONTRACT_NEGATIVE_DIVISOR_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef half_contract(x: int) -> int:\n    requires(lambda: x == 7)\n    ensures(lambda: result() == x // -2)\n    return x // -2\n"
CONTRACT_MIN_BOOL_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef identity(x: int, flag: bool) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() == min(x, flag))\n    return x\n"
FLOAT_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef twice(x: float) -> float:\n    requires(lambda: x >= 0.0)\n    ensures(lambda: result() >= x)\n    return x + x\n"
OLD_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef increment(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() > old(x))\n    return x + 1\n"
MIN_MAX_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef clamp(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= 0)\n    ensures(lambda: result() <= 10)\n    return min(max(x, 0), 10)\n"
STRING_SOURCE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef append_b(x: str) -> str:\n    requires(lambda: x == 'a')\n    ensures(lambda: result() == 'ab')\n    return x + 'b'\n"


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


def test_crosshair_no_counterexample_is_no_counterexample_not_proved(tmp_path: Path) -> None:
    tool = tmp_path / "fake_ok.py"
    tool.write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
    descriptor, _record, evidences, _raw = _setup(tmp_path, CROSSHAIR, {"crosshair_command": ["{python}", str(tool)]})
    assert descriptor.backends[0].id == "crosshair"
    assert evidences[0].status.value == "no_counterexample"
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
    source = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= x)\n    return 2 * x\n"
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
        pytest.param(FLOAT_SOURCE, "NAGINI-FLOAT", id="float"),
        pytest.param(STRING_SOURCE, "NAGINI-STRING", id="string"),
        pytest.param(ZERO_DIVISOR_SOURCE, "NAGINI-ARITHMETIC", id="zero-divisor"),
        pytest.param(UNGUARDED_VARIABLE_DIVISOR_SOURCE, "NAGINI-ARITHMETIC", id="unguarded-variable-divisor"),
        pytest.param(REBOUND_VARIABLE_DIVISOR_SOURCE, "NAGINI-ARITHMETIC", id="rebound-variable-divisor"),
        pytest.param(TRUE_DIVISION_SOURCE, "NAGINI-ARITHMETIC", id="true-division"),
        pytest.param(MIN_ONE_SOURCE, "NAGINI-BUILTIN", id="single-arg-min"),
        pytest.param(MIN_BOOL_SOURCE, "NAGINI-BUILTIN", id="bool-min"),
        pytest.param(CONTRACT_MIN_BOOL_SOURCE, "NAGINI-BUILTIN", id="contract-bool-min"),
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


@pytest.mark.parametrize(
    "source",
    [
        pytest.param(DIVISION_SOURCE, id="positive-literal-floor-division"),
        pytest.param(MODULO_SOURCE, id="positive-literal-modulo"),
        pytest.param(VARIABLE_DIVISOR_SOURCE, id="guarded-variable-floor-division"),
        pytest.param(GUARDED_VARIABLE_MODULO_SOURCE, id="guarded-variable-modulo"),
        pytest.param(NEGATIVE_DIVISOR_SOURCE, id="negative-literal-floor-division"),
        pytest.param(MODULO_NEGATIVE_DIVISOR_SOURCE, id="negative-literal-modulo"),
        pytest.param(CONTRACT_NEGATIVE_DIVISOR_SOURCE, id="contract-negative-literal-floor-division"),
        pytest.param(MIN_MAX_SOURCE, id="two-integer-min-max"),
        pytest.param(MIN_THREE_SOURCE, id="three-argument-max"),
    ],
)
def test_nagini_proves_guarded_arithmetic_and_min_max(tmp_path: Path, source: str) -> None:
    tool = tmp_path / "fake_nagini_ok.py"
    tool.write_text("print('Verification successful')\n", encoding="utf-8")
    _descriptor, _record, evidences, _raw = _setup(
        tmp_path, NAGINI, {"nagini_command": ["{python}", str(tool)]}, source=source
    )
    assert evidences[0].status.value == "proved"
    assert evidences[0].guarantee_scope is not None
    assert evidences[0].guarantee_scope.is_complete()
    assert evidences[0].guarantee_scope.floats == "none"


LOOP_V2_SOURCE = (
    "from pyprove import ensures, invariant, pyprove, requires, result\n"
    "\n"
    "@pyprove\n"
    "def count(n: int) -> int:\n"
    "    requires(lambda: n >= 0)\n"
    "    ensures(lambda: result() == n)\n"
    "    total = 0\n"
    "    for i in range(n):\n"
    "        invariant(lambda: 0 <= i <= n)\n"
    "        total += 1\n"
    "    return total\n"
)


CLASS_V2_SOURCE = (
    "from pyprove import ensures, invariant, old, pyprove, requires, result\n"
    "\n"
    "@pyprove\n"
    "class Counter:\n"
    "    value: int\n"
    "    invariant(lambda self: self.value >= 0)\n"
    "    def add(self, delta: int) -> int:\n"
    "        requires(lambda: delta >= 0)\n"
    "        ensures(lambda: result() == old(self.value) + delta)\n"
    "        self.value += delta\n"
    "        return self.value\n"
)


@pytest.mark.parametrize(
    ("command", "option_key", "code"),
    [
        (CROSSHAIR, "crosshair_command", "CROSSHAIR-CAPABILITY"),
        (ESBMC, "esbmc_command", "ESBMC-CAPABILITY"),
        (TOUCHSTONE, "touchstone_command", "TOUCHSTONE-CAPABILITY"),
    ],
)
def test_advanced_v2_features_fail_closed_before_invoking_limited_adapters(
    tmp_path: Path,
    command: tuple[str, ...],
    option_key: str,
    code: str,
) -> None:
    marker = tmp_path / "invoked"
    tool = tmp_path / "fake_success.py"
    tool.write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('called')\nprint('Verification successful')\n",
        encoding="utf-8",
    )
    _descriptor, _record, evidences, _raw = _setup(
        tmp_path,
        command,
        {option_key: ["{python}", str(tool)]},
        source=LOOP_V2_SOURCE,
    )
    assert evidences[0].status.value == "unsupported"
    assert evidences[0].diagnostics[0].code == code
    assert not marker.exists()


def test_nagini_proves_v2_loop_with_invariants_and_variant(tmp_path: Path) -> None:
    tool = tmp_path / "fake_nagini_loop.py"
    tool.write_text("print('Verification successful')\n", encoding="utf-8")
    _descriptor, _record, evidences, _raw = _setup(
        tmp_path,
        NAGINI,
        {"nagini_command": ["{python}", str(tool)]},
        source=LOOP_V2_SOURCE,
    )
    assert evidences[0].status.value == "proved"
    assert evidences[0].guarantee_scope is not None
    assert evidences[0].guarantee_scope.is_complete()


def test_nagini_gates_method_and_class_invariants_unsupported(tmp_path: Path) -> None:
    marker = tmp_path / "invoked"
    tool = tmp_path / "fake_nagini_class_unsupported.py"
    tool.write_text(
        f"from pathlib import Path\nPath({str(marker)!r}).write_text('called')\nprint('Verification successful')\n",
        encoding="utf-8",
    )
    _descriptor, _record, evidences, _raw = _setup(
        tmp_path,
        NAGINI,
        {"nagini_command": ["{python}", str(tool)]},
        source=CLASS_V2_SOURCE,
    )
    assert evidences[0].status.value == "unsupported"
    assert evidences[0].diagnostics[0].code == "NAGINI-CAPABILITY"
    assert not marker.exists()
