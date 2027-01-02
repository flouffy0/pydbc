"""Probe realistic typed-kernel patterns on pinned Touchstone and Nagini.

Each candidate runs through pyprove verify in an isolated temporary project
with the fixed artifact environment, twice per backend. The deterministic
artifact records the observed status, the stage that blocked it, whether the
raw pinned backend claimed the obligation provable, and backend versions. Wall
clock timings are printed for the research note but never stored in JSON.

The probe fails closed: a missing or differently pinned backend, unstable
repetitions, a timeout/error, or a proved result for the negative kernel whose
false postcondition forbids proof return a non-zero exit code.
"""

from __future__ import annotations

import argparse
import importlib.metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = REPO_ROOT / "artifacts" / "backend-probes" / "typed-kernels.json"
SCHEMA = "pyprove.typed-kernel-probe.v1"
PROBE_DATE = "2027-01-02"
BACKENDS = ("touchstone", "nagini")
PINNED_VERSIONS = {"touchstone": "1.62.0", "nagini": "1.3.1"}
PROJECT_TIMEOUT_MS = {"touchstone": 120_000, "nagini": 240_000}
BACKEND_TIMEOUT_MS = {"touchstone": 30_000, "nagini": 120_000}
CLI_TIMEOUT_SECONDS = 600
MAX_WALL_SECONDS = 900.0
DEFAULT_REPETITIONS = 2
STAGE_VALUES = frozenset({"core_gate", "adapter_precheck", "backend_translation", "backend_result"})
ADAPTER_PRECHECK_SUFFIXES = frozenset(
    {
        "ARITHMETIC",
        "BUILTIN",
        "CAPABILITY",
        "CAPABILITY-OLD-EXPR",
        "CONFIG",
        "ENVIRONMENT",
        "FLOAT",
        "NO-POSTCONDITION",
        "STRING",
        "TERMINATION",
    }
)
TRANSLATION_MARKERS = ("could not translate", "unmodeled", "not supported", "unsupported")
STATUS_TOKENS = frozenset(
    {
        "proved",
        "bounded_proved",
        "runtime_only",
        "trusted",
        "uncontracted",
        "failed",
        "unknown",
        "unsupported",
        "error",
    }
)
PYPROVE_CODE_RE = re.compile(r"PYPROVE-[A-Z]+-[0-9]+")
DURATION_RE = re.compile(r"(?i)(verification took)\s+[0-9]+(?:\.[0-9]+)?\s*(?:s\b|seconds?\b)")


@dataclass(frozen=True, slots=True)
class ProbeCase:
    """One candidate pure typed kernel probed on each pinned backend."""

    id: str
    pattern: str
    function: str
    source: str
    forbid_proved: tuple[str, ...] = ()
    kind: str = "positive"


CASES: tuple[ProbeCase, ...] = (
    ProbeCase(
        id="clamp_bounds",
        pattern="bounds/clamp over three integer parameters",
        function="clamp",
        source="""from pyprove import ensures, pyprove, requires, result


@pyprove
def clamp(x: int, lo: int, hi: int) -> int:
    requires(lambda: lo <= hi)
    requires(lambda: lo <= x and x <= hi)
    ensures(lambda: lo <= result() and result() <= hi)
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x
""",
    ),
    ProbeCase(
        id="guarded_floor_div",
        pattern="guarded integer division and modulo with a positive divisor",
        function="guarded_floor_div",
        source="""from pyprove import ensures, pyprove, requires, result


@pyprove
def guarded_floor_div(x: int, y: int) -> int:
    requires(lambda: x >= 0)
    requires(lambda: y > 0)
    ensures(lambda: result() * y <= x)
    ensures(lambda: x < (result() + 1) * y)
    ensures(lambda: x == result() * y + x % y)
    return x // y
""",
    ),
    ProbeCase(
        id="bool_decision",
        pattern="boolean decision on a scalar comparison",
        function="is_nonnegative",
        source="""from pyprove import ensures, pyprove, result


@pyprove
def is_nonnegative(x: int) -> bool:
    ensures(lambda: result() == (x >= 0))
    return x >= 0
""",
    ),
    ProbeCase(
        id="abs_diff_branch",
        pattern="branching integer absolute difference",
        function="abs_diff",
        source="""from pyprove import ensures, pyprove, result


@pyprove
def abs_diff(x: int, y: int) -> int:
    ensures(lambda: result() >= 0)
    if x >= y:
        return x - y
    return y - x
""",
    ),
    ProbeCase(
        id="finite_for_sum",
        pattern="finite for-loop accumulation with loop invariants",
        function="sum_first",
        source="""from pyprove import ensures, invariant, pyprove, requires, result


@pyprove
def sum_first(n: int) -> int:
    requires(lambda: n >= 0)
    ensures(lambda: result() == n * (n + 1) // 2)
    total = 0
    for i in range(n):
        invariant(lambda: total >= 0)  # noqa: B023
        invariant(lambda: total == i * (i + 1) // 2)  # noqa: B023
        total += i + 1
    return total
""",
    ),
    ProbeCase(
        id="list_first_len",
        pattern="list index and len under a non-empty precondition",
        function="first_plus_len",
        source="""from pyprove import ensures, pyprove, requires, result


@pyprove
def first_plus_len(xs: list[int]) -> int:
    requires(lambda: len(xs) > 0)
    ensures(lambda: result() == xs[0] + len(xs))
    return xs[0] + len(xs)
""",
    ),
    ProbeCase(
        id="list_len_positive",
        pattern="list len without subscript",
        function="size_plus_one",
        source="""from pyprove import ensures, pyprove, requires, result


@pyprove
def size_plus_one(values: list[int]) -> int:
    requires(lambda: len(values) >= 0)
    ensures(lambda: result() == len(values) + 1)
    return len(values) + 1
""",
    ),
    ProbeCase(
        id="string_len_compare",
        pattern="string length comparison",
        function="longer",
        source="""from pyprove import ensures, pyprove, result


@pyprove
def longer(a: str, b: str) -> bool:
    ensures(lambda: result() == (len(a) > len(b)))
    return len(a) > len(b)
""",
    ),
    ProbeCase(
        id="optional_default",
        pattern="optional int with a None branch",
        function="unwrap_or_zero",
        source="""from pyprove import ensures, pyprove, requires, result


@pyprove
def unwrap_or_zero(value: int | None) -> int:
    requires(lambda: value is None or value >= 0)
    ensures(lambda: result() >= 0)
    if value is None:
        return 0
    return value
""",
    ),
    ProbeCase(
        id="dataclass_result",
        pattern="frozen dataclass returned through result(Point) field access",
        function="make_point",
        source="""from dataclasses import dataclass

from pyprove import ensures, pyprove, requires, result


@dataclass(frozen=True)
class Point:
    x: int
    y: int


@pyprove
def make_point(value: int) -> Point:
    requires(lambda: value >= 0)
    ensures(lambda: result(Point).x == value)
    ensures(lambda: result(Point).y == value)
    return Point(value, value)
""",
    ),
    ProbeCase(
        id="class_method_add",
        pattern="instance method on a class with an invariant",
        function="Box.add",
        source="""from pyprove import ensures, invariant, pyprove, requires, result


@pyprove
class Box:
    value: int
    invariant(lambda self: self.value >= 0)

    def add(self, delta: int) -> int:
        requires(lambda: delta >= 0)
        ensures(lambda: result() == self.value + delta)
        self.value += delta
        return self.value
""",
    ),
    ProbeCase(
        id="list_sum_loop",
        pattern="while-loop list accumulation with a variant",
        function="list_sum",
        source="""from pyprove import ensures, forall, implies, invariant, pyprove, requires, result, typed, variant


@pyprove
def list_sum(values: list[int]) -> int:
    requires(lambda: forall(int, lambda i: implies(i >= 0, implies(i < len(values), values[i] >= typed(0, int)))))
    ensures(lambda: result() >= 0)
    total = 0
    index = 0
    while index < len(values):
        invariant(lambda: 0 <= index <= len(values))  # noqa: B023
        invariant(lambda: total >= 0)  # noqa: B023
        variant(lambda: len(values) - index)  # noqa: B023
        total += values[index]
        index += 1
    return total
""",
    ),
    ProbeCase(
        id="abs_diff_negative",
        pattern="false postcondition for the branching absolute difference",
        function="abs_diff_negative",
        source="""from pyprove import ensures, pyprove, result


@pyprove
def abs_diff_negative(x: int, y: int) -> int:
    ensures(lambda: result() < 0)
    if x >= y:
        return x - y
    return y - x
""",
        forbid_proved=BACKENDS,
        kind="negative",
    ),
)


@dataclass(frozen=True, slots=True)
class Diagnostic:
    """One sanitized adapter diagnostic attached to an observation."""

    code: str
    message: str


@dataclass(frozen=True, slots=True)
class Observation:
    """One isolated pyprove verify observation for a case and backend."""

    adapter_version: str
    backend: str
    blocker_stage: str
    case_id: str
    diagnostics: tuple[Diagnostic, ...]
    elapsed: float
    exit_code: int | None
    raw_backend_provable: bool
    raw_backend_verdict: str
    run: int
    status: str


def _fixed_environment() -> dict[str, str]:
    """Return the deterministic environment used for every CLI invocation."""
    env = os.environ.copy()
    env.update(
        {
            "COLUMNS": "80",
            "LC_ALL": "C.UTF-8",
            "NO_COLOR": "1",
            "PYPROVE_TODAY": PROBE_DATE,
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONHASHSEED": "0",
            "TZ": "UTC",
        }
    )
    env.pop("FORCE_COLOR", None)
    return env


def _find_tool(name: str) -> str | None:
    """Locate an adapter or backend executable outside and inside the venv."""
    found = shutil.which(name)
    if found is not None:
        return found
    candidates = (Path(sys.executable).parent / name, Path.home() / ".local" / "bin" / name)
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def _nagini_version(path: str) -> str:
    """Read the pinned Nagini version from its isolated tool interpreter."""
    try:
        first_line = Path(path).read_text(encoding="utf-8").splitlines()[0]
    except (OSError, IndexError):
        return "unknown"
    if not first_line.startswith("#!"):
        return "unknown"
    interpreter = first_line[2:].strip().split()[0]
    completed = subprocess.run(  # noqa: S603 - fixed local tool metadata query
        [interpreter, "-c", "import importlib.metadata as m; print(m.version('nagini'))"],
        text=True,
        capture_output=True,
        timeout=20,
        check=False,
    )
    if completed.returncode == 0 and completed.stdout.strip():
        return completed.stdout.strip()
    return "unknown"


def _tool_version(backend: str, path: str) -> str:
    """Return the installed version of one pinned backend tool."""
    if backend == "touchstone":
        return importlib.metadata.version("touchstone-prover")
    return _nagini_version(path)


def _toml_value(value: object) -> str:
    """Render a small Python value as an inline TOML value."""
    if isinstance(value, dict):
        entries = ", ".join(f"{json.dumps(str(key))} = {_toml_value(item)}" for key, item in value.items())
        return "{ " + entries + " }"
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    return str(value)


def _write_project(root: Path, case: ProbeCase, backend: str, adapter: str, tool: str) -> None:
    """Write one isolated project with a single pinned backend configuration."""
    root.mkdir(parents=True)
    (root / "app.py").write_text(case.source, encoding="utf-8")
    if backend == "touchstone":
        options: dict[str, object] = {
            "touchstone_command": [tool],
            "touchstone_timeout_ms": BACKEND_TIMEOUT_MS[backend],
        }
    else:
        options = {"nagini_command": [tool], "nagini_timeout_ms": BACKEND_TIMEOUT_MS[backend]}
    lines = [
        "[tool.pyprove]",
        f"backend = {json.dumps(backend)}",
        'cache_dir = ".pyprove/cache"',
        "preflight = false",
        'paths = ["."]',
        "",
        f"[tool.pyprove.backends.{backend}]",
        f"command = {_toml_value([adapter])}",
        f"timeout_ms = {PROJECT_TIMEOUT_MS[backend]}",
        f"options = {_toml_value(options)}",
        "",
    ]
    (root / "pyproject.toml").write_text("\n".join(lines), encoding="utf-8")


def _clean_text(text: str, replacements: list[tuple[str, str]]) -> str:
    """Replace host-specific paths so an artifact stays reproducible."""
    cleaned = DURATION_RE.sub(r"\1 <duration>", text)
    for old, new in replacements:
        if old:
            cleaned = cleaned.replace(old, new)
    return cleaned


def _diagnostic_rows(raw: object, replacements: list[tuple[str, str]]) -> tuple[Diagnostic, ...]:
    """Validate and sanitize adapter diagnostic rows from a CLI report."""
    if not isinstance(raw, list):
        return ()
    return tuple(
        Diagnostic(
            code=_clean_text(str(item.get("code", "")), replacements),
            message=_clean_text(str(item.get("message", "")), replacements),
        )
        for item in raw
        if isinstance(item, dict)
    )


def _cli_error_code(stderr: str) -> str:
    """Extract a pyprove diagnostic code from CLI stderr, if present."""
    match = PYPROVE_CODE_RE.search(stderr)
    return match.group(0) if match is not None else "PROBE-CLI-ERROR"


def _blocker_stage(backend: str, status: str, diagnostics: tuple[Diagnostic, ...]) -> str:
    """Classify where the pinned path stopped for one observation."""
    codes = [diagnostic.code for diagnostic in diagnostics]
    if any(code.startswith("PYPROVE-") for code in codes):
        return "core_gate"
    stage = "backend_result"
    for code in codes:
        prefix, _, suffix = code.partition("-")
        if prefix.lower() != backend:
            continue
        if suffix == "TRANSLATE":
            return "backend_translation"
        if backend == "touchstone" and suffix in {"SCOPE", "TERMINATION"}:
            stage = "backend_result"
        elif suffix in ADAPTER_PRECHECK_SUFFIXES:
            stage = "adapter_precheck"
        elif suffix in {"UNKNOWN", "UNSUPPORTED"}:
            messages = " ".join(diagnostic.message.lower() for diagnostic in diagnostics)
            stage = "backend_translation" if any(marker in messages for marker in TRANSLATION_MARKERS) else stage
        else:
            stage = "backend_result"
        break
    if stage == "backend_result" and status == "unsupported" and not codes:
        return "core_gate"
    return stage


def _raw_backend_provable(backend: str, status: str, diagnostics: tuple[Diagnostic, ...]) -> bool:
    """Whether the pinned tool itself claimed the obligation provable.

    Touchstone can return a raw PROVED verdict that the adapter then downgrades
    to unknown for incomplete termination or environment scope; both cases count
    as raw backend provable. A gate or precheck that never invokes the tool does
    not.
    """
    if status == "proved":
        return True
    codes = {diagnostic.code for diagnostic in diagnostics}
    return (
        backend == "touchstone" and status == "unknown" and bool(codes & {"TOUCHSTONE-SCOPE", "TOUCHSTONE-TERMINATION"})
    )


def _raw_backend_verdict(stage: str, status: str, *, raw_provable: bool) -> str:
    """Return a compact raw-backend verdict token for the artifact."""
    if stage in {"adapter_precheck", "core_gate"}:
        return "not_invoked"
    if raw_provable:
        return "proved"
    if status == "failed":
        return "refuted"
    if status in {"error", "unknown", "unsupported"}:
        return status
    return "not_verdict"


def _error_observation(  # noqa: PLR0913 - explicit failure evidence fields
    *,
    backend: str,
    case: ProbeCase,
    code: str,
    exit_code: int | None,
    message: str,
    run_index: int,
    stage: str,
    elapsed: float = 0.0,
) -> Observation:
    """Build one failed observation without repeating the evidence shape."""
    return Observation(
        adapter_version="unknown",
        backend=backend,
        blocker_stage=stage,
        case_id=case.id,
        diagnostics=(Diagnostic(code=code, message=message),),
        elapsed=elapsed,
        exit_code=exit_code,
        raw_backend_provable=False,
        raw_backend_verdict="not_verdict",
        run=run_index,
        status="error",
    )


def _verify_once(  # noqa: PLR0913 - one isolated run needs its explicit context
    *,
    case: ProbeCase,
    backend: str,
    run_index: int,
    base: Path,
    env: dict[str, str],
    adapter: str,
    tool: str,
) -> Observation:
    """Run one candidate once in a fresh isolated project and parse its report."""
    root = base / f"run{run_index}-{backend}-{case.id}"
    _write_project(root, case, backend, adapter, tool)
    replacements = [(str(root), "<project>"), (str(base), "<tmp>"), (str(Path.home()), "~")]
    command = [
        sys.executable,
        "-m",
        "pyprove",
        "verify",
        str(root),
        "--backend",
        backend,
        "--fresh",
        "--all",
        "--format",
        "json",
    ]
    started = time.perf_counter()
    try:
        completed = subprocess.run(  # noqa: S603 - fixed local pyprove CLI invocation
            command,
            cwd=REPO_ROOT,
            env=env,
            text=True,
            capture_output=True,
            timeout=CLI_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return _error_observation(
            backend=backend,
            case=case,
            code="PROBE-TIMEOUT",
            exit_code=None,
            message="pyprove verify exceeded the probe timeout",
            run_index=run_index,
            stage="backend_result",
            elapsed=time.perf_counter() - started,
        )
    elapsed = time.perf_counter() - started
    if not completed.stdout.strip():
        code = _cli_error_code(completed.stderr)
        return _error_observation(
            backend=backend,
            case=case,
            code=code,
            exit_code=completed.returncode,
            message=_clean_text(completed.stderr.strip()[:1000], replacements),
            run_index=run_index,
            stage="core_gate"
            if code.startswith(("PYPROVE-CONTRACT", "PYPROVE-CONFIG", "PYPROVE-EXTRACT"))
            else "backend_result",
            elapsed=elapsed,
        )
    try:
        report = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        return _error_observation(
            backend=backend,
            case=case,
            code="PROBE-CLI-JSON",
            exit_code=completed.returncode,
            message=_clean_text(str(exc), replacements),
            run_index=run_index,
            stage="backend_result",
            elapsed=elapsed,
        )
    if not isinstance(report, dict) or not isinstance(report.get("obligations"), list):
        return _error_observation(
            backend=backend,
            case=case,
            code="PROBE-CLI-REPORT",
            exit_code=completed.returncode,
            message="CLI JSON report has no obligations list",
            run_index=run_index,
            stage="backend_result",
            elapsed=elapsed,
        )
    item_path = f"app.{case.function}"
    rows = [item for item in report["obligations"] if isinstance(item, dict) and item.get("item_path") == item_path]
    if len(rows) != 1:
        manifest_diagnostics = _diagnostic_rows(report.get("diagnostics"), replacements)
        diagnostics = manifest_diagnostics or (
            Diagnostic(code="PROBE-NO-OBLIGATION", message=f"expected one obligation for {item_path}"),
        )
        return Observation(
            adapter_version="unknown",
            backend=backend,
            blocker_stage="core_gate",
            case_id=case.id,
            diagnostics=diagnostics,
            elapsed=elapsed,
            exit_code=completed.returncode,
            raw_backend_provable=False,
            raw_backend_verdict="not_verdict",
            run=run_index,
            status="error",
        )
    row = rows[0]
    status = str(row.get("status", "error"))
    if status not in STATUS_TOKENS:
        status = "error"
    diagnostics = _diagnostic_rows(row.get("diagnostics"), replacements)
    adapter_info = row.get("adapter")
    adapter_version = str(adapter_info.get("version", "unknown")) if isinstance(adapter_info, dict) else "unknown"
    stage = _blocker_stage(backend, status, diagnostics)
    raw_provable = _raw_backend_provable(backend, status, diagnostics)
    return Observation(
        adapter_version=adapter_version,
        backend=backend,
        blocker_stage=stage,
        case_id=case.id,
        diagnostics=diagnostics,
        elapsed=elapsed,
        exit_code=completed.returncode,
        raw_backend_provable=raw_provable,
        raw_backend_verdict=_raw_backend_verdict(stage, status, raw_provable=raw_provable),
        run=run_index,
        status=status,
    )


def _aborted_observation(case: ProbeCase, backend: str, run_index: int) -> Observation:
    """Build the evidence row for work skipped after the wall budget elapsed."""
    return _error_observation(
        backend=backend,
        case=case,
        code="PROBE-WALL-BUDGET",
        exit_code=None,
        message="probe stopped at the wall-time budget",
        run_index=run_index,
        stage="backend_result",
    )


def _build_artifact(  # noqa: PLR0913 - artifact sections are explicit inputs
    observations: list[Observation],
    *,
    backends: tuple[str, ...],
    cases: tuple[ProbeCase, ...],
    versions: dict[str, str],
    repetitions: int,
    wall_budget_ok: bool,
) -> dict[str, Any]:
    """Build the deterministic pyprove.typed-kernel-probe.v1 artifact."""
    grouped: dict[tuple[str, str], list[Observation]] = {}
    for observation in observations:
        grouped.setdefault((observation.backend, observation.case_id), []).append(observation)
    adapter_versions = {
        backend: next(
            (
                observation.adapter_version
                for observation in observations
                if observation.backend == backend and observation.adapter_version != "unknown"
            ),
            "unknown",
        )
        for backend in backends
    }
    rows: list[dict[str, Any]] = []
    status_counts: dict[str, int] = {}
    stage_counts: dict[str, int] = {}
    unstable = 0
    forbidden = 0
    error_observations = 0
    for backend in backends:
        for case in cases:
            runs = sorted(grouped[(backend, case.id)], key=lambda item: item.run)
            statuses = [run.status for run in runs]
            signatures = [
                (
                    run.status,
                    run.blocker_stage,
                    run.raw_backend_provable,
                    tuple(sorted({diagnostic.code for diagnostic in run.diagnostics})),
                )
                for run in runs
            ]
            stable = len(set(signatures)) == 1
            if not stable:
                unstable += 1
            status = statuses[0]
            stage = runs[0].blocker_stage
            forbidden_proved = status == "proved" and backend in case.forbid_proved
            if forbidden_proved:
                forbidden += 1
            status_counts[status] = status_counts.get(status, 0) + 1
            stage_counts[stage] = stage_counts.get(stage, 0) + 1
            error_observations += sum(1 for run in runs if run.status == "error")
            rows.append(
                {
                    "adapter_version": adapter_versions[backend],
                    "backend": backend,
                    "backend_version": versions[backend],
                    "blocker_stage": stage,
                    "diagnostic_codes": sorted({diagnostic.code for run in runs for diagnostic in run.diagnostics}),
                    "diagnostics": [{"code": item.code, "message": item.message} for item in runs[0].diagnostics],
                    "exit_codes": [run.exit_code for run in runs],
                    "forbid_proved": list(case.forbid_proved),
                    "forbidden_proved": forbidden_proved,
                    "function": f"app.{case.function}",
                    "id": case.id,
                    "kind": case.kind,
                    "pattern": case.pattern,
                    "raw_backend_provable": any(run.raw_backend_provable for run in runs),
                    "raw_backend_verdict": runs[0].raw_backend_verdict,
                    "repetitions": len(runs),
                    "runs": [
                        {
                            "blocker_stage": run.blocker_stage,
                            "diagnostic_codes": sorted({item.code for item in run.diagnostics}),
                            "exit_code": run.exit_code,
                            "raw_backend_provable": run.raw_backend_provable,
                            "raw_backend_verdict": run.raw_backend_verdict,
                            "run": run.run,
                            "status": run.status,
                        }
                        for run in runs
                    ],
                    "stable_across_runs": stable,
                    "status": status,
                    "statuses": statuses,
                }
            )
    backend_rows = [
        {
            "adapter_version": adapter_versions[backend],
            "id": backend,
            "pinned_version": PINNED_VERSIONS[backend],
            "tool_version": versions[backend],
            "version_matches_pinned": versions[backend] == PINNED_VERSIONS[backend],
        }
        for backend in backends
    ]
    passed = unstable == 0 and forbidden == 0 and error_observations == 0 and wall_budget_ok
    return {
        "backends": backend_rows,
        "cases": rows,
        "date": PROBE_DATE,
        "environment": {
            "columns": "80",
            "lc_all": "C.UTF-8",
            "no_color": "1",
            "python": platform.python_version(),
            "pythonhashseed": "0",
            "tz": "UTC",
        },
        "schema": SCHEMA,
        "summary": {
            "backend_count": len(backends),
            "candidate_kernels": len(cases),
            "error_observations": error_observations,
            "forbidden_proved": forbidden,
            "negative_kernels": sum(1 for case in cases if case.kind == "negative"),
            "observations": len(observations),
            "repetitions": repetitions,
            "stage_counts": dict(sorted(stage_counts.items())),
            "status_counts": dict(sorted(status_counts.items())),
            "unstable_cases": unstable,
            "wall_budget_ok": wall_budget_ok,
            "passed": passed,
        },
    }


def _write_json(path: Path, payload: object) -> None:
    """Write deterministic, sorted, timestamp-free JSON."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=True) + "\n", encoding="utf-8")


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    """Parse probe command-line options."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--runs", type=int, default=DEFAULT_REPETITIONS)
    parser.add_argument("--backend", action="append", choices=BACKENDS, dest="backends")
    parser.add_argument("--case", action="append", choices=[case.id for case in CASES], dest="cases")
    return parser.parse_args(argv)


def _resolve_setups(backends: tuple[str, ...]) -> tuple[dict[str, dict[str, str]], dict[str, str]] | None:
    """Resolve and pin-check every adapter and backend executable."""
    setups: dict[str, dict[str, str]] = {}
    versions: dict[str, str] = {}
    for backend in backends:
        adapter = _find_tool(f"pyprove-adapter-{backend}")
        tool = _find_tool(backend)
        if adapter is None or tool is None:
            missing = f"pyprove-adapter-{backend}" if adapter is None else backend
            print(f"probe error: pinned backend executable is missing: {missing}", file=sys.stderr)
            return None
        try:
            version = _tool_version(backend, tool)
        except importlib.metadata.PackageNotFoundError:
            print(f"probe error: cannot read the {backend} tool version", file=sys.stderr)
            return None
        if version != PINNED_VERSIONS[backend]:
            print(f"probe error: {backend} {version} is not the pinned {PINNED_VERSIONS[backend]}", file=sys.stderr)
            return None
        setups[backend] = {"adapter": adapter, "tool": tool}
        versions[backend] = version
    return setups, versions


def _run_probe(
    *,
    cases: tuple[ProbeCase, ...],
    backends: tuple[str, ...],
    setups: dict[str, dict[str, str]],
    env: dict[str, str],
    repetitions: int,
) -> tuple[list[Observation], list[float], bool]:
    """Run every selected case in fresh projects and detect the wall budget."""
    observations: list[Observation] = []
    run_elapsed: list[float] = []
    wall_budget_ok = True
    with tempfile.TemporaryDirectory(prefix="pyprove-typed-kernel-probe-") as raw:
        base = Path(raw)
        for run_index in range(repetitions):
            started = time.perf_counter()
            aborted = False
            for backend in backends:
                for case in cases:
                    observations.append(
                        _verify_once(
                            case=case,
                            backend=backend,
                            run_index=run_index,
                            base=base,
                            env=env,
                            adapter=setups[backend]["adapter"],
                            tool=setups[backend]["tool"],
                        )
                    )
                    if time.perf_counter() - started > MAX_WALL_SECONDS:
                        aborted = True
                        break
                if aborted:
                    break
            run_elapsed.append(time.perf_counter() - started)
            if aborted:
                wall_budget_ok = False
                break
    seen = {(observation.run, observation.backend, observation.case_id) for observation in observations}
    observations.extend(
        _aborted_observation(case, backend, run_index)
        for run_index in range(repetitions)
        for backend in backends
        for case in cases
        if (run_index, backend, case.id) not in seen
    )
    return observations, run_elapsed, wall_budget_ok


def _print_report(
    artifact: dict[str, Any],
    observations: list[Observation],
    backends: tuple[str, ...],
    run_elapsed: list[float],
    output: Path,
) -> None:
    """Print the deterministic case lines plus non-JSON host timings."""
    for row in artifact["cases"]:
        print(
            f"{row['id']} [{row['backend']}] status={row['status']} stage={row['blocker_stage']} "
            f"raw_provable={row['raw_backend_provable']} stable={row['stable_across_runs']}"
        )
    per_backend = {
        backend: sum(observation.elapsed for observation in observations if observation.backend == backend)
        for backend in backends
    }
    timings = ", ".join(f"{backend}={per_backend[backend]:.2f}s" for backend in backends)
    runs_text = ", ".join(f"{value:.2f}s" for value in run_elapsed)
    print(f"timings (host wall clock, not in JSON): {timings}; runs={runs_text}")
    summary = artifact["summary"]
    print(f"wrote {output}")
    print(
        "probe "
        + ("passed" if summary["passed"] else "FAILED")
        + f": kernels={summary['candidate_kernels']} observations={summary['observations']} "
        + f"unstable={summary['unstable_cases']} forbidden_proved={summary['forbidden_proved']} "
        + f"errors={summary['error_observations']} wall_budget_ok={summary['wall_budget_ok']}"
    )


def main(argv: list[str] | None = None) -> int:
    """Run the probe and return 0 only for a stable, fully accepted matrix."""
    args = _parse_args(argv)
    if args.runs < 1:
        print("probe error: --runs must be positive", file=sys.stderr)
        return 2
    backends = tuple(args.backends) if args.backends else BACKENDS
    selected = tuple(case for case in CASES if args.cases is None or case.id in args.cases)
    resolved = _resolve_setups(backends)
    if resolved is None:
        return 2
    setups, versions = resolved
    observations, run_elapsed, wall_budget_ok = _run_probe(
        cases=selected,
        backends=backends,
        setups=setups,
        env=_fixed_environment(),
        repetitions=args.runs,
    )
    artifact = _build_artifact(
        observations,
        backends=backends,
        cases=selected,
        versions=versions,
        repetitions=args.runs,
        wall_budget_ok=wall_budget_ok,
    )
    _write_json(args.output, artifact)
    _print_report(artifact, observations, backends, run_elapsed, args.output)
    return 0 if artifact["summary"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
