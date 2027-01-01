"""Measure cold and warm cache reuse for examples/incremental with Nagini."""

from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pyprove.errors import PyproveError
from pyprove.protocol import AdapterDescriptor, describe_adapter

REPO_ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = REPO_ROOT / "examples" / "incremental"
ARTIFACT = REPO_ROOT / "artifacts" / "verification" / "incremental-timing.json"
SCHEMA = "pyprove.incremental-timing.v1"
TODAY_ENV = "2026-12-31"
TIMEOUT_SECONDS = 900
CACHE_LINE = re.compile(r"cache: hits=(\d+) fresh=(\d+) adapter_spawns=(\d+)")
COLD_ARGS = ["verify", "examples/incremental", "--fresh", "--all", "--format", "detailed"]
WARM_ARGS = ["verify", "examples/incremental", "--all", "--format", "detailed"]
EXPECTED_OBLIGATIONS = 2


@dataclass(frozen=True, slots=True)
class TimedRun:
    """Observed result of one externally timed CLI invocation."""

    exit_code: int
    wall_seconds: float
    output: str
    stderr: str
    cache_hits: int
    fresh_obligations: int
    adapter_spawns: int


def _fixed_environment() -> dict[str, str]:
    env = os.environ.copy()
    env.update(
        {
            "PYTHONHASHSEED": "0",
            "TZ": "UTC",
            "LC_ALL": "C.UTF-8",
            "PYPROVE_TODAY": TODAY_ENV,
            "PYTHONDONTWRITEBYTECODE": "1",
            "COLUMNS": "80",
            "NO_COLOR": "1",
        }
    )
    env.pop("FORCE_COLOR", None)
    return env


def _parse_cache(output: str) -> tuple[int, int, int]:
    match = CACHE_LINE.search(output)
    if match is None:
        msg = "human output did not contain a deterministic cache summary line"
        raise RuntimeError(msg)
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def _run_timed(uv: str, arguments: list[str], env: dict[str, str]) -> TimedRun:
    bash = shutil.which("bash") or "/bin/bash"
    with tempfile.TemporaryDirectory(prefix="pyprove-incremental-time-") as raw:
        directory = Path(raw)
        output_path = directory / "stdout.txt"
        stderr_path = directory / "stderr.txt"
        command = [uv, "run", "--frozen", "pyprove", *arguments]
        shell = 'out="$1"; err="$2"; shift 2; TIMEFORMAT=%R; { time "$@" >"$out" 2>"$err"; } 2>&1'
        completed = subprocess.run(  # noqa: S603 - fixed local CLI invocation
            [bash, "-c", shell, "bash", str(output_path), str(stderr_path), *command],
            cwd=REPO_ROOT,
            env=env,
            text=True,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
        output = output_path.read_text(encoding="utf-8") if output_path.exists() else ""
        stderr = stderr_path.read_text(encoding="utf-8") if stderr_path.exists() else ""
    time_lines = [line.strip() for line in completed.stdout.splitlines() if line.strip()]
    if not time_lines:
        msg = f"external time produced no measurement; stderr={completed.stderr.strip()[:500]}"
        raise RuntimeError(msg)
    try:
        wall_seconds = float(time_lines[-1])
    except ValueError as exc:
        msg = f"cannot parse external time value {time_lines[-1]!r}"
        raise RuntimeError(msg) from exc
    cache_hits, fresh_obligations, adapter_spawns = _parse_cache(output)
    return TimedRun(
        exit_code=completed.returncode,
        wall_seconds=wall_seconds,
        output=output,
        stderr=stderr,
        cache_hits=cache_hits,
        fresh_obligations=fresh_obligations,
        adapter_spawns=adapter_spawns,
    )


def _descriptor() -> AdapterDescriptor:
    adapter = Path(sys.executable).with_name("pyprove-adapter-nagini")
    try:
        return describe_adapter((str(adapter),), REPO_ROOT, timeout_ms=30_000)
    except (PyproveError, OSError) as exc:
        msg = f"cannot describe pinned Nagini adapter at {adapter}: {exc}"
        raise RuntimeError(msg) from exc


def _backend_record(descriptor: AdapterDescriptor) -> dict[str, object]:
    backend = descriptor.backends[0]
    return {
        "adapter": {"id": descriptor.adapter_id, "version": descriptor.adapter_version},
        "id": backend.id,
        "version": backend.version,
        "proof_strength": backend.proof_strength,
        "solver": None if backend.solver_id is None else {"id": backend.solver_id, "version": backend.solver_version},
        "translation_id": str(descriptor.capability("translation_id")),
    }


def _run_problems(cold: TimedRun, warm: TimedRun) -> list[str]:
    problems: list[str] = []
    if "pyprove verify [PASS]" not in cold.output:
        problems.append("cold output is not a PASS report")
    if cold.cache_hits != 0 or cold.fresh_obligations != EXPECTED_OBLIGATIONS or cold.adapter_spawns <= 0:
        problems.append(
            f"cold counters unexpected: hits={cold.cache_hits} fresh={cold.fresh_obligations} "
            f"spawns={cold.adapter_spawns}"
        )
    if cold.output.count("provenance: fresh") != EXPECTED_OBLIGATIONS:
        problems.append("cold output did not show two fresh obligations")
    if "pyprove verify [PASS]" not in warm.output:
        problems.append("warm output is not a PASS report")
    if warm.cache_hits != EXPECTED_OBLIGATIONS or warm.fresh_obligations != 0 or warm.adapter_spawns != 0:
        problems.append(
            f"warm counters unexpected: hits={warm.cache_hits} fresh={warm.fresh_obligations} "
            f"spawns={warm.adapter_spawns}"
        )
    if warm.output.count("provenance: cache") != EXPECTED_OBLIGATIONS or "provenance: fresh" in warm.output:
        problems.append("warm output did not show two cached obligations")
    for label, run in (("cold", cold), ("warm", warm)):
        if "\x1b" in run.output:
            problems.append(f"{label} output contains ANSI escapes")
        if run.stderr.strip():
            problems.append(f"{label} stderr is not empty: {run.stderr.strip()[:200]}")
    return problems


def main() -> int:
    """Run cold/warm measurements, enforce assertions and write the artifact."""
    uv = shutil.which("uv")
    if uv is None:
        print("run_incremental_timing: uv is missing", file=sys.stderr)
        return 2
    env = _fixed_environment()
    shutil.rmtree(EXAMPLE / ".pyprove" / "cache", ignore_errors=True)
    cold = _run_timed(uv, COLD_ARGS, env)
    if cold.exit_code != 0:
        print(f"cold run failed ({cold.exit_code}):\n{cold.output}\n{cold.stderr}", file=sys.stderr)
        return 1
    warm = _run_timed(uv, WARM_ARGS, env)
    if warm.exit_code != 0:
        print(f"warm run failed ({warm.exit_code}):\n{warm.output}\n{warm.stderr}", file=sys.stderr)
        return 1
    problems = _run_problems(cold, warm)
    if problems:
        for problem in problems:
            print(f"run_incremental_timing: {problem}", file=sys.stderr)
        return 1
    descriptor = _descriptor()
    payload = {
        "schema": SCHEMA,
        "date": datetime.now(UTC).date().isoformat(),
        "host": platform.platform(),
        "python": platform.python_version(),
        "backend": _backend_record(descriptor),
        "environment": {
            "PYTHONHASHSEED": "0",
            "TZ": "UTC",
            "LC_ALL": "C.UTF-8",
            "PYPROVE_TODAY": TODAY_ENV,
            "COLUMNS": "80",
            "NO_COLOR": "1",
        },
        "timing_method": "bash builtin time (TIMEFORMAT=%R; external wall-clock seconds)",
        "commands": {
            "cold": "uv run --frozen pyprove verify examples/incremental --fresh --all --format detailed",
            "warm": "uv run --frozen pyprove verify examples/incremental --all --format detailed",
        },
        "runs": {
            "cold": {
                "exit_code": cold.exit_code,
                "wall_seconds": cold.wall_seconds,
                "cache_hits": cold.cache_hits,
                "fresh_obligations": cold.fresh_obligations,
                "adapter_spawns": cold.adapter_spawns,
                "output": cold.output,
            },
            "warm": {
                "exit_code": warm.exit_code,
                "wall_seconds": warm.wall_seconds,
                "cache_hits": warm.cache_hits,
                "fresh_obligations": warm.fresh_obligations,
                "adapter_spawns": warm.adapter_spawns,
                "output": warm.output,
            },
        },
        "notes": (
            "Wall-clock timings are host-dependent and recorded only in this non-hermetic artifact; "
            "deterministic reports contain cache/spawn counters without wall-clock values."
        ),
    }
    ARTIFACT.parent.mkdir(parents=True, exist_ok=True)
    ARTIFACT.write_text(json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(
        f"incremental timing written to {ARTIFACT}: cold={cold.wall_seconds:.2f}s "
        f"warm={warm.wall_seconds:.2f}s spawns={cold.adapter_spawns}->{warm.adapter_spawns}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
