"""Verify the pyprove dogfood obligation with the real Touchstone backend."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = "pyprove.numeric.clamp_int"


def _environment(cache_dir: Path) -> dict[str, str]:
    """Return a fixed environment that keeps cache writes inside cache_dir."""
    env = os.environ.copy()
    env.update(
        {
            "PYTHONHASHSEED": "0",
            "TZ": "UTC",
            "LC_ALL": "C.UTF-8",
            "NO_COLOR": "1",
            "PYPROVE_CACHE_DIR": str(cache_dir),
        }
    )
    venv_bin = str(Path(sys.executable).parent)
    env["PATH"] = venv_bin + os.pathsep + env.get("PATH", "")
    return env


def _command() -> list[str]:
    """Return the dogfood verification command."""
    return [
        sys.executable,
        "-m",
        "pyprove",
        "verify",
        ".",
        "--backend",
        "touchstone",
        "--function",
        TARGET,
        "--fresh",
        "--all",
        "--format",
        "json",
        "--no-preflight",
    ]


def _statuses(stdout: str) -> dict[str, str]:
    """Return obligation statuses keyed by item path from a verify JSON payload."""
    payload = json.loads(stdout)
    rows = payload.get("obligations", [])
    if not isinstance(rows, list):
        msg = "verify JSON payload has no obligations list"
        raise TypeError(msg)
    statuses: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict):
            msg = "verify JSON obligation row is not an object"
            raise TypeError(msg)
        item_path = row.get("item_path")
        status = row.get("status")
        if isinstance(item_path, str) and isinstance(status, str):
            statuses[item_path] = status
    return statuses


def main() -> int:
    """Run the dogfood proof and report whether the obligation is proved."""
    with tempfile.TemporaryDirectory(prefix="pyprove-dogfood-") as raw:
        env = _environment(Path(raw) / "cache")
        if shutil.which("touchstone", path=env["PATH"]) is None:
            print("touchstone is missing; run scripts/install-dev-backends.sh", file=sys.stderr)
            return 2
        completed = subprocess.run(  # noqa: S603 - fixed local pyprove command
            _command(),
            cwd=ROOT,
            text=True,
            capture_output=True,
            timeout=300,
            check=False,
            env=env,
        )
    if not completed.stdout.strip():
        print(completed.stderr.strip() or f"pyprove exited with {completed.returncode}", file=sys.stderr)
        return 1 if completed.returncode != 0 else 2
    try:
        statuses = _statuses(completed.stdout)
    except (json.JSONDecodeError, TypeError) as exc:
        print(f"cannot parse verify output: {exc}", file=sys.stderr)
        return 2
    status = statuses.get(TARGET)
    if completed.returncode != 0 or status != "proved":
        print(f"{TARGET}: expected proved, got {status or 'missing'} (exit {completed.returncode})", file=sys.stderr)
        return 1
    print(f"{TARGET}: proved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
