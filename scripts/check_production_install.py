from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = {
    "pyprove-adapter-mock": "mock",
    "pyprove-adapter-crosshair": "crosshair",
    "pyprove-adapter-esbmc": "esbmc",
    "pyprove-adapter-touchstone": "touchstone",
    "pyprove-adapter-nagini": "nagini",
}
FORBIDDEN_DISTRIBUTIONS = {
    "crosshair-tool",
    "z3-solver",
    "touchstone-prover",
    "touchstone",
    "cvc5",
    "nagini",
    "esbmc",
}


def _run(
    arguments: list[str],
    *,
    input_text: str | None = None,
    timeout: float = 180.0,
) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(  # noqa: S603 - fixed local tool invocations
        arguments,
        cwd=ROOT,
        input=input_text,
        text=True,
        capture_output=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"command failed ({completed.returncode}): {arguments[:3]}\n"
            f"stdout: {completed.stdout[-1000:]}\nstderr: {completed.stderr[-1000:]}"
        )
    return completed


def _describe(script: Path, expected_id: str) -> None:
    request = json.dumps({"protocol": "pyprove-adapter/1", "id": 1, "method": "describe", "params": {}}) + "\n"
    completed = _run([str(script)], input_text=request, timeout=30.0)
    lines = [line for line in completed.stdout.splitlines() if line.strip()]
    if len(lines) != 1:
        raise RuntimeError(f"{script.name} returned {len(lines)} frames")
    frame = json.loads(lines[0])
    adapter_id = frame.get("result", {}).get("adapter", {}).get("id")
    if adapter_id != expected_id:
        raise RuntimeError(f"{script.name} described adapter {adapter_id!r}, expected {expected_id!r}")


def main() -> int:
    uv = shutil.which("uv")
    if uv is None:
        print("uv is missing", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="pyprove-production-install-") as raw:
        tmp = Path(raw)
        dist = tmp / "dist"
        try:
            _run([uv, "build", "--wheel", "--out-dir", str(dist)])
            wheels = sorted(dist.glob("pyprove-*.whl"))
            if len(wheels) != 1:
                raise RuntimeError(f"expected one wheel, found {[wheel.name for wheel in wheels]}")
            venv = tmp / "venv"
            _run([uv, "venv", "--python", sys.executable, str(venv)])
            python = venv / "bin" / "python"
            _run([uv, "pip", "install", "--python", str(python), "--offline", str(wheels[0])])
            probe = """import importlib.metadata as metadata
import json
import sys
import pyprove

loaded = sorted(
    name for name in sys.modules if name == "pyprove.adapters" or name.startswith("pyprove.adapters.")
)
distributions = sorted((item.metadata["Name"] or "").lower() for item in metadata.distributions())
scripts = sorted(item.name for item in metadata.entry_points(group="console_scripts"))
print(json.dumps({"distributions": distributions, "loaded": loaded, "scripts": scripts}))
"""
            completed = _run([str(python), "-c", probe])
            payload = json.loads(completed.stdout.strip())
            distributions = set(payload["distributions"])
            if distributions != {"pyprove"}:
                raise RuntimeError(f"production venv contains unexpected distributions: {sorted(distributions)}")
            forbidden = sorted(distributions & FORBIDDEN_DISTRIBUTIONS)
            if forbidden:
                raise RuntimeError(f"production venv contains backend packages: {forbidden}")
            if payload["loaded"]:
                raise RuntimeError(f"importing pyprove loaded adapters: {payload['loaded']}")
            scripts = set(payload["scripts"])
            missing = sorted(set(ADAPTERS) - scripts)
            if missing:
                raise RuntimeError(f"wheel is missing adapter entry points: {missing}")
            for name, expected_id in ADAPTERS.items():
                _describe(venv / "bin" / name, expected_id)
        except (OSError, RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            print(f"production install check failed: {exc}", file=sys.stderr)
            return 1
    print(
        "production install check passed: only pyprove installed; no backend dependencies; "
        "all five adapter entry points describe successfully"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
