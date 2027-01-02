"""Measure cold and warm per-obligation timings for selected typed kernels.

The script runs selected example and corpus kernels through pyprove verify with
the pinned Touchstone 1.62.0 and Nagini 1.3.1 backends. Wall-clock timings are
host-dependent and are recorded only in the timing artifact and benchmark
document; deterministic report artifacts never include timing values.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

REPO_ROOT = Path(__file__).resolve().parents[1]
CORPUS_MANIFEST = REPO_ROOT / "tests" / "fixtures" / "backends" / "corpus" / "corpus.json"
DEFAULT_OUTPUT = REPO_ROOT / "artifacts" / "benchmarks" / "typed-kernels-timings.json"
DEFAULT_MARKDOWN = REPO_ROOT / "docs" / "benchmarks" / "typed-kernels.md"
SCHEMA = "pyprove.typed-kernels-timings.v1"
CLI_TIMEOUT_SECONDS = 900
REAL_TIMEOUTS_MS = {"touchstone": 120_000, "nagini": 240_000}
REAL_TOOL_NAMES = {"touchstone": "touchstone", "nagini": "nagini"}
PINNED_VERSIONS = {"touchstone": "1.62.0", "nagini": "1.3.1"}
BENCHMARK_COMMAND = (
    "scripts/install-dev-backends.sh --check && "
    "uv run python scripts/run_perf_benchmark.py --output artifacts/benchmarks/typed-kernels-timings.json"
)
COLD_COMMAND = "<python> -m pyprove verify <project> --backend <backend> --fresh --all --format json"
WARM_COMMAND = "<python> -m pyprove verify <project> --backend <backend> --all --format json"


class BenchmarkError(Exception):
    """Raised when a benchmark invocation cannot produce a valid observation."""


@dataclass(frozen=True, slots=True)
class Kernel:
    """One selected kernel with the backends benchmarked for it."""

    id: str
    source: str
    function: str
    case_id: str | None
    backends: tuple[str, ...]


KERNELS: tuple[Kernel, ...] = (
    Kernel(
        id="corpus-positive-double",
        source="tests/fixtures/backends/corpus/positive_double/app.py",
        function="double",
        case_id="positive_double",
        backends=("touchstone", "nagini"),
    ),
    Kernel(
        id="typed-kernel-clamp-bounds",
        source="tests/fixtures/backends/corpus/typed_kernel_clamp_bounds/app.py",
        function="clamp_bounds",
        case_id="typed_kernel_clamp_bounds",
        backends=("touchstone", "nagini"),
    ),
    Kernel(
        id="typed-kernel-accumulate-loop",
        source="tests/fixtures/backends/corpus/typed_kernel_accumulate_loop/app.py",
        function="accumulate",
        case_id="typed_kernel_accumulate_loop",
        backends=("nagini",),
    ),
    Kernel(
        id="typed-kernel-optional-default",
        source="tests/fixtures/backends/corpus/typed_kernel_optional_default_positive/app.py",
        function="unwrap_or_zero",
        case_id="typed_kernel_optional_default_positive",
        backends=("nagini",),
    ),
    Kernel(
        id="example-incremental-sum-first",
        source="examples/incremental/counting.py",
        function="sum_first",
        case_id=None,
        backends=("nagini",),
    ),
    Kernel(
        id="example-incremental-increment",
        source="examples/incremental/ranges.py",
        function="increment",
        case_id=None,
        backends=("nagini",),
    ),
)


@dataclass(frozen=True, slots=True)
class BackendSetup:
    """Resolved pinned backend command configuration."""

    backend: str
    adapter_command: tuple[str, ...]
    options: dict[str, object]
    timeout_ms: int
    tool_path: str
    version: str


@dataclass(frozen=True, slots=True)
class RunSample:
    """Observed result of one cold or warm CLI invocation."""

    exit_code: int
    wall_seconds: float
    status: str
    provenance: str
    obligation_id: str
    cache_hits: int
    fresh_obligations: int
    adapter_spawns: int


@dataclass(frozen=True, slots=True)
class RunRecord:
    """Cold and warm observations for one kernel and backend."""

    kernel: str
    source: str
    function: str
    case_id: str | None
    backend: str
    cold: RunSample
    warm: RunSample


def _fixed_environment() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "PYTHONHASHSEED": "0",
            "TZ": "UTC",
            "LC_ALL": "C.UTF-8",
            "PYTHONDONTWRITEBYTECODE": "1",
            "COLUMNS": "80",
            "NO_COLOR": "1",
        }
    )
    env.pop("FORCE_COLOR", None)
    return env


def _find_executable(name: str) -> str | None:
    found = shutil.which(name)
    if found is not None:
        return found
    fallback = Path.home() / ".local" / "bin" / name
    if fallback.is_file() and os.access(fallback, os.X_OK):
        return str(fallback)
    return None


def _nagini_version(tool_path: str) -> str:
    try:
        first_line = Path(tool_path).read_text(encoding="utf-8").splitlines()[0]
    except (OSError, IndexError):
        return "unknown"
    if not first_line.startswith("#!"):
        return "unknown"
    interpreter = first_line[2:].strip().split()[0]
    completed = subprocess.run(  # noqa: S603 - read package metadata of the isolated tool environment
        [interpreter, "-c", "import importlib.metadata as m; print(m.version('nagini'))"],
        text=True,
        capture_output=True,
        timeout=20,
        check=False,
    )
    if completed.returncode == 0 and completed.stdout.strip():
        return completed.stdout.strip()
    return "unknown"


def _tool_version(backend: str, tool_path: str) -> str:
    if backend == "touchstone":
        try:
            return importlib.metadata.version("touchstone-prover")
        except importlib.metadata.PackageNotFoundError:
            return "unknown"
    if backend == "nagini":
        return _nagini_version(tool_path)
    msg = f"unsupported benchmark backend {backend!r}"
    raise BenchmarkError(msg)


def _backend_setup(backend: str) -> BackendSetup:
    adapter = Path(sys.executable).with_name(f"pyprove-adapter-{backend}")
    if not adapter.is_file():
        msg = f"pyprove-adapter-{backend} is missing at {adapter}; run uv sync --locked"
        raise BenchmarkError(msg)
    tool_name = REAL_TOOL_NAMES[backend]
    tool = _find_executable(tool_name)
    if tool is None:
        msg = f"{tool_name} is missing; run scripts/install-dev-backends.sh"
        raise BenchmarkError(msg)
    version = _tool_version(backend, tool)
    expected = PINNED_VERSIONS[backend]
    if version != expected:
        msg = f"{backend} version mismatch: expected {expected}, got {version}"
        raise BenchmarkError(msg)
    if backend == "touchstone":
        options: dict[str, object] = {
            "touchstone_command": [tool],
            "touchstone_timeout_ms": 30_000,
        }
    else:
        options = {
            "nagini_command": [tool],
            "nagini_timeout_ms": 120_000,
        }
    return BackendSetup(
        backend=backend,
        adapter_command=(str(adapter),),
        options=options,
        timeout_ms=REAL_TIMEOUTS_MS[backend],
        tool_path=tool,
        version=version,
    )


def _toml_value(value: object) -> str:
    if isinstance(value, dict):
        entries = ", ".join(f"{json.dumps(str(key))} = {_toml_value(item)}" for key, item in value.items())
        return "{ " + entries + " }"
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    return str(value)


def _write_project(root: Path, source: str, setup: BackendSetup) -> None:
    root.mkdir(parents=True)
    (root / "app.py").write_text(source, encoding="utf-8")
    lines = [
        "[tool.pyprove]",
        f"backend = {json.dumps(setup.backend)}",
        'cache_dir = ".pyprove/cache"',
        "preflight = false",
        'paths = ["."]',
        "",
        f"[tool.pyprove.backends.{setup.backend}]",
        f"command = {_toml_value(list(setup.adapter_command))}",
        f"timeout_ms = {setup.timeout_ms}",
        f"options = {_toml_value(setup.options)}",
        "",
    ]
    (root / "pyproject.toml").write_text("\n".join(lines), encoding="utf-8")


def _require_int(mapping: dict[str, object], key: str, context: str) -> int:
    value = mapping.get(key)
    if not isinstance(value, int) or isinstance(value, bool):
        msg = f"{context}.{key} must be an integer"
        raise BenchmarkError(msg)
    return value


def _parse_report(stdout: str, context: str) -> dict[str, object]:
    try:
        parsed = json.loads(stdout)
    except json.JSONDecodeError as exc:
        msg = f"{context} stdout is not JSON: {exc}"
        raise BenchmarkError(msg) from exc
    if not isinstance(parsed, dict):
        msg = f"{context} JSON report is not an object"
        raise BenchmarkError(msg)
    return cast("dict[str, object]", parsed)


def _run_once(project: Path, backend: str, *, fresh: bool, env: dict[str, str]) -> RunSample:
    command = [
        sys.executable,
        "-m",
        "pyprove",
        "verify",
        ".",
        "--backend",
        backend,
        "--all",
        "--format",
        "json",
    ]
    if fresh:
        command.append("--fresh")
    started = time.perf_counter()
    try:
        completed = subprocess.run(  # noqa: S603 - fixed local CLI invocation
            command,
            cwd=project,
            env=env,
            text=True,
            capture_output=True,
            timeout=CLI_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        msg = f"{backend} verify timed out after {CLI_TIMEOUT_SECONDS}s"
        raise BenchmarkError(msg) from exc
    wall_seconds = time.perf_counter() - started
    context = f"{backend} {'cold' if fresh else 'warm'} verify"
    report = _parse_report(completed.stdout, context)
    obligations = report.get("obligations")
    if not isinstance(obligations, list) or len(obligations) != 1:
        msg = f"{context} expected exactly one obligation, got {obligations!r}"
        raise BenchmarkError(msg)
    row = obligations[0]
    if not isinstance(row, dict):
        msg = f"{context} obligation is not an object"
        raise BenchmarkError(msg)
    summary = report.get("summary")
    if not isinstance(summary, dict):
        msg = f"{context} report summary is not an object"
        raise BenchmarkError(msg)
    return RunSample(
        exit_code=completed.returncode,
        wall_seconds=round(wall_seconds, 6),
        status=str(row.get("status", "error")),
        provenance=str(row.get("provenance", "unknown")),
        obligation_id=str(row.get("obligation_id", "")),
        cache_hits=_require_int(summary, "cache_hits", context),
        fresh_obligations=_require_int(summary, "fresh_obligations", context),
        adapter_spawns=_require_int(summary, "adapter_spawns", context),
    )


def _case_forbids_proved(case: dict[str, object] | None, backend: str, status: str) -> bool:
    if status != "proved" or case is None:
        return False
    if case.get("kind") != "positive":
        return True
    forbid = case.get("forbid_proved", [])
    if isinstance(forbid, list) and backend in forbid:
        return True
    expected = case.get("expected", {})
    if isinstance(expected, dict):
        values = expected.get(backend)
        if isinstance(values, list) and "proved" not in values:
            return True
    return False


def _validate_sample(
    sample: RunSample,
    *,
    kernel: Kernel,
    backend: str,
    cold: bool,
    case: dict[str, object] | None,
) -> list[str]:
    label = f"{kernel.id}/{backend}/{'cold' if cold else 'warm'}"
    problems: list[str] = []
    if sample.exit_code != 0:
        problems.append(f"{label} exited {sample.exit_code}")
    if sample.status != "proved":
        problems.append(f"{label} status is {sample.status!r}, expected 'proved'")
    if _case_forbids_proved(case, backend, sample.status):
        problems.append(f"{label} reported forbidden proved status")
    expected_provenance = "fresh" if cold else "cache"
    if sample.provenance != expected_provenance:
        problems.append(f"{label} provenance is {sample.provenance!r}, expected {expected_provenance!r}")
    if cold:
        if sample.cache_hits != 0 or sample.fresh_obligations != 1 or sample.adapter_spawns <= 0:
            problems.append(
                f"{label} counters unexpected: hits={sample.cache_hits} "
                f"fresh={sample.fresh_obligations} spawns={sample.adapter_spawns}"
            )
    elif sample.cache_hits != 1 or sample.fresh_obligations != 0 or sample.adapter_spawns != 0:
        problems.append(
            f"{label} counters unexpected: hits={sample.cache_hits} "
            f"fresh={sample.fresh_obligations} spawns={sample.adapter_spawns}"
        )
    return problems


def _load_corpus_cases() -> dict[str, dict[str, object]]:
    try:
        raw = json.loads(CORPUS_MANIFEST.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        msg = f"cannot read corpus manifest {CORPUS_MANIFEST}: {exc}"
        raise BenchmarkError(msg) from exc
    if not isinstance(raw, dict):
        msg = "corpus manifest is not an object"
        raise BenchmarkError(msg)
    cases = raw.get("cases")
    if not isinstance(cases, list):
        msg = "corpus manifest cases is not a list"
        raise BenchmarkError(msg)
    result: dict[str, dict[str, object]] = {}
    for item in cases:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            result[item["id"]] = item
    return result


def _sanitize(value: object, replacements: tuple[tuple[str, str], ...]) -> object:
    if isinstance(value, str):
        text = value
        for old, new in replacements:
            if old:
                text = text.replace(old, new)
        return text
    if isinstance(value, list):
        return [_sanitize(item, replacements) for item in value]
    if isinstance(value, dict):
        return {str(key): _sanitize(item, replacements) for key, item in value.items()}
    return value


def _sample_dict(sample: RunSample) -> dict[str, object]:
    return {
        "adapter_spawns": sample.adapter_spawns,
        "cache_hits": sample.cache_hits,
        "exit_code": sample.exit_code,
        "fresh_obligations": sample.fresh_obligations,
        "obligation_id": sample.obligation_id,
        "provenance": sample.provenance,
        "status": sample.status,
        "wall_seconds": sample.wall_seconds,
    }


def _backend_record(setup: BackendSetup, replacements: tuple[tuple[str, str], ...]) -> dict[str, object]:
    return {
        "adapter_command": _sanitize(list(setup.adapter_command), replacements),
        "options": _sanitize(setup.options, replacements),
        "timeout_ms": setup.timeout_ms,
        "tool_version": setup.version,
    }


def _build_payload(  # noqa: PLR0913 - explicit benchmark metadata fields
    *,
    date: str,
    host: dict[str, str],
    versions: dict[str, str],
    environment: dict[str, str],
    setups: dict[str, BackendSetup],
    runs: list[RunRecord],
) -> dict[str, object]:
    replacements = ((str(REPO_ROOT), "<repo>"), (str(Path.home()), "~"))
    configurations = {backend: _backend_record(setup, replacements) for backend, setup in sorted(setups.items())}
    kernel_rows = [
        {
            "backends": list(kernel.backends),
            "case_id": kernel.case_id,
            "function": kernel.function,
            "id": kernel.id,
            "source": kernel.source,
        }
        for kernel in KERNELS
    ]
    run_rows = [
        {
            "backend": run.backend,
            "case_id": run.case_id,
            "cold": _sample_dict(run.cold),
            "function": run.function,
            "kernel": run.kernel,
            "source": run.source,
            "warm": _sample_dict(run.warm),
        }
        for run in runs
    ]
    return {
        "backends": configurations,
        "commands": {
            "benchmark": BENCHMARK_COMMAND,
            "cold": COLD_COMMAND,
            "warm": WARM_COMMAND,
        },
        "date": date,
        "environment": environment,
        "host": host,
        "host_dependent": True,
        "kernels": kernel_rows,
        "runs": run_rows,
        "schema": SCHEMA,
        "timing_method": "time.perf_counter() around each pyprove CLI subprocess (external wall-clock seconds)",
        "versions": versions,
    }


def _render_markdown(
    *,
    date: str,
    host: dict[str, str],
    versions: dict[str, str],
    environment: dict[str, str],
    runs: list[RunRecord],
) -> str:
    lines = [
        "# Typed kernel cold/warm benchmark",
        "",
        "This document and `artifacts/benchmarks/typed-kernels-timings.json` record",
        "single-run wall-clock measurements for selected typed kernels on one host.",
        "Wall-clock timings are host-dependent and non-deterministic; do not use them",
        "as cross-machine thresholds. Deterministic report artifacts never include",
        "timing values.",
        "",
        "## Recorded environment",
        "",
        f"- date: {date}",
        f"- host: {host['node']} ({host['platform']}, {host['machine']})",
        f"- Python: {versions['python']}",
        f"- pyprove: {versions['pyprove']}",
        f"- touchstone-prover: {versions['touchstone-prover']}",
        f"- nagini: {versions['nagini']}",
        "- fixed env: " + ", ".join(f"{key}={value}" for key, value in sorted(environment.items())),
        "",
        "## Commands",
        "",
        "Reproduce the recorded run:",
        "",
        "```sh",
        BENCHMARK_COMMAND,
        "```",
        "",
        "Per-run commands executed in an isolated temporary project per kernel and backend:",
        "",
        "```sh",
        COLD_COMMAND,
        WARM_COMMAND,
        "```",
        "",
        "## Per-obligation results",
        "",
        "| Kernel | Backend | Obligation | Status | Cold wall (s) | Warm wall (s) | Cold hits/fresh/spawns | Warm hits/fresh/spawns |",
        "| --- | --- | --- | --- | ---: | ---: | --- | --- |",
    ]
    for run in runs:
        cold = run.cold
        warm = run.warm
        lines.append(
            f"| {run.kernel} | {run.backend} | {cold.obligation_id} | {cold.status} | "
            f"{cold.wall_seconds:.3f} | {warm.wall_seconds:.3f} | "
            f"{cold.cache_hits}/{cold.fresh_obligations}/{cold.adapter_spawns} | "
            f"{warm.cache_hits}/{warm.fresh_obligations}/{warm.adapter_spawns} |"
        )
    lines.extend(
        [
            "",
            "Cold runs use `--fresh` and bypass cache reads; warm runs reuse cached",
            "proved obligations and spawn no adapter process. Timing values come from",
            "`time.perf_counter()` around the CLI subprocess on the recorded host.",
            "",
        ]
    )
    return "\n".join(lines)


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        default=str(DEFAULT_OUTPUT),
        help="timing JSON artifact path (default: artifacts/benchmarks/typed-kernels-timings.json)",
    )
    parser.add_argument(
        "--markdown",
        default=str(DEFAULT_MARKDOWN),
        help="benchmark markdown document path (default: docs/benchmarks/typed-kernels.md)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the cold/warm benchmark and write the timing artifact and document."""
    args = _parse_args(argv)
    try:
        setups = {backend: _backend_setup(backend) for backend in ("touchstone", "nagini")}
        corpus_cases = _load_corpus_cases()
    except BenchmarkError as exc:
        print(f"run_perf_benchmark: {exc}", file=sys.stderr)
        return 2
    env = _fixed_environment()
    runs: list[RunRecord] = []
    problems: list[str] = []
    with tempfile.TemporaryDirectory(prefix="pyprove-perf-benchmark-") as raw:
        base = Path(raw)
        for kernel in KERNELS:
            source_path = REPO_ROOT / kernel.source
            if not source_path.is_file():
                problems.append(f"{kernel.id}: missing source {kernel.source}")
                continue
            source = source_path.read_text(encoding="utf-8")
            case = corpus_cases.get(kernel.case_id) if kernel.case_id is not None else None
            if kernel.case_id is not None and case is None:
                problems.append(f"{kernel.id}: corpus case {kernel.case_id!r} is missing")
                continue
            for backend in kernel.backends:
                setup = setups[backend]
                project = base / f"{kernel.id}-{backend}"
                _write_project(project, source, setup)
                try:
                    cold = _run_once(project, backend, fresh=True, env=env)
                    warm = _run_once(project, backend, fresh=False, env=env)
                except BenchmarkError as exc:
                    problems.append(f"{kernel.id}/{backend}: {exc}")
                    continue
                problems.extend(_validate_sample(cold, kernel=kernel, backend=backend, cold=True, case=case))
                problems.extend(_validate_sample(warm, kernel=kernel, backend=backend, cold=False, case=case))
                runs.append(
                    RunRecord(
                        kernel=kernel.id,
                        source=kernel.source,
                        function=kernel.function,
                        case_id=kernel.case_id,
                        backend=backend,
                        cold=cold,
                        warm=warm,
                    )
                )
    if problems:
        for problem in problems:
            print(f"run_perf_benchmark: {problem}", file=sys.stderr)
        return 1
    host = {
        "machine": platform.machine(),
        "node": platform.node(),
        "platform": platform.platform(),
        "system": platform.system(),
    }
    versions = {
        "nagini": setups["nagini"].version,
        "pyprove": importlib.metadata.version("pyprove"),
        "python": platform.python_version(),
        "touchstone-prover": setups["touchstone"].version,
    }
    environment = {
        "COLUMNS": "80",
        "LC_ALL": "C.UTF-8",
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": "0",
        "TZ": "UTC",
    }
    date = datetime.now(UTC).date().isoformat()
    payload = _build_payload(
        date=date,
        host=host,
        versions=versions,
        environment=environment,
        setups=setups,
        runs=runs,
    )
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    markdown_path = Path(args.markdown)
    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown = _render_markdown(
        date=date,
        host=host,
        versions=versions,
        environment=environment,
        runs=runs,
    )
    markdown_path.write_text(markdown, encoding="utf-8")
    print(f"typed kernel benchmark written to {output_path} and {markdown_path}: {len(runs)} kernel/backend runs")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
