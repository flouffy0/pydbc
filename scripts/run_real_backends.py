from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = textwrap.dedent(
    """
    from pyprove import requires, ensures

    @requires("x >= 0")
    @ensures("result >= x")
    def double(x: int) -> int:
        return 2 * x

    @requires("x >= 0")
    @ensures("result > x")
    def bad(x: int) -> int:
        return x
    """
)

EXPECTED = {
    "crosshair": {"app.double:contract": "unknown", "app.bad:contract": "failed"},
    "esbmc": {"app.double:contract": "bounded_proved", "app.bad:contract": "failed"},
    "touchstone": {"app.double:contract": "proved", "app.bad:contract": "failed"},
    "nagini": {"app.double:contract": "proved", "app.bad:contract": "failed"},
}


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


def _find_backend(name: str) -> str | None:
    found = shutil.which(name)
    if found:
        return found
    fallback = Path.home() / ".local" / "bin" / name
    if fallback.is_file() and os.access(fallback, os.X_OK):
        return str(fallback)
    return None


def _run_backend(base: Path, backend: str) -> tuple[dict[str, str], str]:
    root = base / backend
    root.mkdir(parents=True)
    (root / "app.py").write_text(SOURCE, encoding="utf-8")
    adapter = _find_backend(f"pyprove-adapter-{backend}")
    if adapter is None:
        raise RuntimeError(f"pyprove-adapter-{backend} entry point is missing; run uv sync")
    if backend == "crosshair":
        backend_command = _find_backend("crosshair")
        if backend_command is None:
            raise RuntimeError("crosshair is missing")
        # crosshair is a Python script; run it through the project's interpreter PATH
        options: dict[str, object] = {"crosshair_command": ["crosshair", "check"]}
    elif backend == "esbmc":
        backend_command = _find_backend("esbmc")
        if backend_command is None:
            raise RuntimeError("esbmc is missing")
        options = {"esbmc_command": [backend_command], "unwind": 2}
    elif backend == "touchstone":
        backend_command = _find_backend("touchstone")
        if backend_command is None:
            raise RuntimeError("touchstone is missing")
        options = {"touchstone_command": [backend_command], "touchstone_timeout_ms": 30000}
    elif backend == "nagini":
        backend_command = _find_backend("nagini")
        if backend_command is None:
            raise RuntimeError("nagini is missing")
        options = {"nagini_command": [backend_command], "nagini_timeout_ms": 120000}
    else:
        raise RuntimeError(f"unknown backend {backend}")
    config = "\n".join(
        [
            "[tool.pyprove]",
            f"backend = {json.dumps(backend)}",
            "preflight = false",
            'paths = ["."]',
            "",
            f"[tool.pyprove.backends.{backend}]",
            f"command = {_toml_value([adapter])}",
            f"options = {_toml_value(options)}",
            "",
        ]
    )
    (root / "pyproject.toml").write_text(config, encoding="utf-8")
    env = os.environ.copy()
    env.setdefault("PYTHONHASHSEED", "0")
    env.setdefault("TZ", "UTC")
    env.setdefault("LC_ALL", "C.UTF-8")
    completed = subprocess.run(  # noqa: S603 - fixed local pyprove command
        [sys.executable, "-m", "pyprove", "verify", "--fresh", "--format", "json", "--all", str(root)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        timeout=240,
        check=False,
        env=env,
    )
    if not completed.stdout.strip():
        return {}, completed.stderr.strip() or f"exit {completed.returncode}"
    payload = json.loads(completed.stdout)
    statuses = {row["obligation_id"]: row["status"] for row in payload["obligations"]}
    return statuses, ""


def main() -> int:
    missing = [name for name in ("crosshair", "esbmc", "touchstone", "nagini") if _find_backend(name) is None]
    if missing:
        print(f"missing backends: {', '.join(missing)}", file=sys.stderr)
        print("run scripts/install-dev-backends.sh in development", file=sys.stderr)
        return 2
    failed = False
    with tempfile.TemporaryDirectory(prefix="pyprove-real-backends-") as raw:
        base = Path(raw)
        for backend in ("crosshair", "esbmc", "touchstone", "nagini"):
            try:
                statuses, error = _run_backend(base, backend)
            except (OSError, RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
                print(f"{backend:10s} ERROR {exc}", file=sys.stderr)
                failed = True
                continue
            if error:
                print(f"{backend:10s} ERROR {error}", file=sys.stderr)
                failed = True
                continue
            expected = EXPECTED[backend]
            ok = statuses == expected
            print(f"{backend:10s} {'OK' if ok else 'MISMATCH'} {statuses}")
            if not ok:
                print(f"           expected {expected}", file=sys.stderr)
                failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
