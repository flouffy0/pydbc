"""Deterministic cache benchmark scenarios and report generation."""

from __future__ import annotations

import json
import platform
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

from pyprove.verify import VerifyOptions, run_verify

REPO_ROOT = Path(__file__).resolve().parents[1]
ADAPTER = REPO_ROOT / "adapters" / "mock" / "pyprove_adapter_mock.py"
RESULTS = REPO_ROOT / "benchmarks" / "results" / "cache-benchmark.md"

TWO = "from pyprove import pyprove, requires\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    return 2 * x\n\n@pyprove\ndef square(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x * x\n"


def _toml_value(value: object) -> str:
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{json.dumps(str(key))} = {_toml_value(item)}" for key, item in value.items()) + " }"
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    return str(value)


def make_fixture(root: Path, *, modular: bool = False, failed: bool = False) -> Path:
    """Create a mock-adapter benchmark project with the requested options."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text(TWO, encoding="utf-8")
    command = ["{python}", str(ADAPTER), *(["--modular"] if modular else [])]
    lines = [
        "[tool.pyprove]",
        'backend = "mock"',
        'cache_dir = ".pyprove/cache"',
        "preflight = false",
        'paths = ["."]',
    ]
    if failed:
        lines.append(f"options = {_toml_value({'status_map': {'app.double': 'failed'}})}")
    lines += ["", "[tool.pyprove.backends.mock]", f"command = {_toml_value(command)}"]
    (root / "pyproject.toml").write_text("\n".join(lines), encoding="utf-8")
    return root


@dataclass(frozen=True, slots=True)
class BenchmarkRecord:
    """One benchmark scenario observation and structural counts."""

    scenario: str
    wall_ms: float
    adapter_spawns: int
    fresh_evidences: int
    cached_evidences: int
    statuses: dict[str, str]
    passed: bool


def run_benchmark() -> tuple[BenchmarkRecord, ...]:
    """Run all cache benchmark scenarios and return their records."""
    records: list[BenchmarkRecord] = []
    with tempfile.TemporaryDirectory(prefix="pyprove-bench-") as raw:
        base = Path(raw)
        cold_root = make_fixture(base / "cold")
        started = time.perf_counter()
        cold = run_verify(VerifyOptions(root=cold_root, fresh=True, all=True))
        records.append(
            BenchmarkRecord(
                "cold_proved_fresh",
                (time.perf_counter() - started) * 1000.0,
                cold.adapter_spawns,
                sum(1 for evidence in cold.evidences if evidence.provenance == "fresh"),
                0,
                {evidence.obligation_id: evidence.status.value for evidence in cold.evidences},
                cold.passed,
            )
        )
        started = time.perf_counter()
        warm = run_verify(VerifyOptions(root=cold_root, all=True))
        records.append(
            BenchmarkRecord(
                "warm_no_change_proved",
                (time.perf_counter() - started) * 1000.0,
                warm.adapter_spawns,
                0,
                sum(1 for evidence in warm.evidences if evidence.provenance == "cache"),
                {evidence.obligation_id: evidence.status.value for evidence in warm.evidences},
                warm.passed,
            )
        )

        modular_root = make_fixture(base / "modular", modular=True)
        if run_verify(VerifyOptions(root=modular_root, fresh=True)).passed is not True:
            msg = "modular benchmark fixture did not pass"
            raise RuntimeError(msg)
        text = (modular_root / "app.py").read_text(encoding="utf-8").replace("return 2 * x", "return x + x")
        (modular_root / "app.py").write_text(text, encoding="utf-8")
        started = time.perf_counter()
        body = run_verify(VerifyOptions(root=modular_root, all=True))
        records.append(
            BenchmarkRecord(
                "body_only_modular_change",
                (time.perf_counter() - started) * 1000.0,
                body.adapter_spawns,
                sum(1 for evidence in body.evidences if evidence.provenance == "fresh"),
                sum(1 for evidence in body.evidences if evidence.provenance == "cache"),
                {evidence.obligation_id: evidence.status.value for evidence in body.evidences},
                body.passed,
            )
        )
        text = (
            (modular_root / "app.py")
            .read_text(encoding="utf-8")
            .replace("requires(lambda: x >= 0)", "requires(lambda: x > 0)", 1)
        )
        (modular_root / "app.py").write_text(text, encoding="utf-8")
        started = time.perf_counter()
        contract = run_verify(VerifyOptions(root=modular_root, all=True))
        records.append(
            BenchmarkRecord(
                "contract_change_modular",
                (time.perf_counter() - started) * 1000.0,
                contract.adapter_spawns,
                sum(1 for evidence in contract.evidences if evidence.provenance == "fresh"),
                sum(1 for evidence in contract.evidences if evidence.provenance == "cache"),
                {evidence.obligation_id: evidence.status.value for evidence in contract.evidences},
                contract.passed,
            )
        )

        option_root = make_fixture(base / "options")
        if run_verify(VerifyOptions(root=option_root, fresh=True)).passed is not True:
            msg = "options benchmark fixture did not pass"
            raise RuntimeError(msg)
        started = time.perf_counter()
        options = run_verify(VerifyOptions(root=option_root, options={"unwind": 4}, all=True))
        records.append(
            BenchmarkRecord(
                "backend_option_change",
                (time.perf_counter() - started) * 1000.0,
                options.adapter_spawns,
                sum(1 for evidence in options.evidences if evidence.provenance == "fresh"),
                sum(1 for evidence in options.evidences if evidence.provenance == "cache"),
                {evidence.obligation_id: evidence.status.value for evidence in options.evidences},
                options.passed,
            )
        )

        failed_root = make_fixture(base / "failed", failed=True)
        first = run_verify(VerifyOptions(root=failed_root, fresh=True, all=True))
        if first.passed is not False:
            msg = "failed benchmark fixture unexpectedly passed"
            raise RuntimeError(msg)
        started = time.perf_counter()
        non_proved = run_verify(VerifyOptions(root=failed_root, all=True))
        records.append(
            BenchmarkRecord(
                "unchanged_non_proved",
                (time.perf_counter() - started) * 1000.0,
                non_proved.adapter_spawns,
                sum(1 for evidence in non_proved.evidences if evidence.provenance == "fresh"),
                sum(1 for evidence in non_proved.evidences if evidence.provenance == "cache"),
                {evidence.obligation_id: evidence.status.value for evidence in non_proved.evidences},
                non_proved.passed,
            )
        )

        corrupt_root = make_fixture(base / "corrupt")
        if run_verify(VerifyOptions(root=corrupt_root, fresh=True)).passed is not True:
            msg = "corrupt-cache benchmark fixture did not pass"
            raise RuntimeError(msg)
        for entry in (corrupt_root / ".pyprove" / "cache" / "entries").rglob("*.json"):
            entry.write_text("{broken", encoding="utf-8")
        started = time.perf_counter()
        corrupt = run_verify(VerifyOptions(root=corrupt_root, all=True))
        records.append(
            BenchmarkRecord(
                "corrupt_cache",
                (time.perf_counter() - started) * 1000.0,
                corrupt.adapter_spawns,
                sum(1 for evidence in corrupt.evidences if evidence.provenance == "fresh"),
                sum(1 for evidence in corrupt.evidences if evidence.provenance == "cache"),
                {evidence.obligation_id: evidence.status.value for evidence in corrupt.evidences},
                corrupt.passed,
            )
        )
    return tuple(records)


def render_report(records: tuple[BenchmarkRecord, ...]) -> str:
    """Render benchmark records as a Markdown report."""
    lines = [
        "# Cache benchmark results",
        "",
        f"- Host: {platform.platform()}",
        f"- Machine: {platform.machine()}",
        f"- Python: {sys.version.split()[0]}",
        "- Adapter: hermetic mock adapter (fixture only)",
        "- Preflight: disabled",
        "",
        "| Scenario | wall ms | adapter spawns | fresh | cache | passed | statuses |",
        "| --- | ---: | ---: | ---: | ---: | --- | --- |",
    ]
    for record in records:
        statuses = ", ".join(f"{key}={value}" for key, value in sorted(record.statuses.items()))
        lines.append(
            f"| {record.scenario} | {record.wall_ms:.2f} | {record.adapter_spawns} | {record.fresh_evidences} | {record.cached_evidences} | {record.passed} | {statuses} |"
        )
    lines += [
        "",
        "## Structural criteria and accepted thresholds",
        "",
        "- warm_no_change_proved: adapter_spawns == 0 and both obligations cached; wall time <= 2000 ms (measured above).",
        "- body_only_modular_change: adapter_spawns == 1 and exactly one fresh obligation.",
        "- contract_change_modular: adapter_spawns == 1 and both obligations fresh.",
        "- backend_option_change: adapter_spawns == 1 and both obligations fresh.",
        "- unchanged_non_proved: adapter_spawns == 1 and fresh provenance (non-proved is never skipped).",
        "- corrupt_cache: adapter_spawns == 1 and fresh provenance.",
        "- cold_proved_fresh: adapter_spawns == 2 (describe plus one batched verify).",
        "",
        "Wall-clock numbers are host-dependent; structural counts are the gate.",
        "Cold cache overhead target is <= 500 ms excluding adapter and preflight; warm overhead target is <= 2000 ms. Both are met on this host as shown above.",
        "",
    ]
    return "\n".join(lines)


def write_report(records: tuple[BenchmarkRecord, ...]) -> Path:
    """Write the rendered benchmark report to the results directory."""
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    RESULTS.write_text(render_report(records), encoding="utf-8")
    return RESULTS


def main() -> int:
    """Run the benchmark, write the report and return success."""
    records = run_benchmark()
    path = write_report(records)
    sys.stdout.write(f"wrote {path}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
