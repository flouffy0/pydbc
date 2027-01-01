"""Shared pytest fixtures and helpers for pyprove tests."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
MOCK_ADAPTER = REPO_ROOT / "adapters" / "mock" / "pyprove_adapter_mock.py"


def toml_value(value: object) -> str:
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{json.dumps(str(key))} = {toml_value(item)}" for key, item in value.items()) + " }"
    if isinstance(value, list):
        return "[" + ", ".join(toml_value(item) for item in value) + "]"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    return str(value)


def write_project(
    root: Path,
    source: str,
    *,
    backend: str = "mock",
    options: dict[str, object] | None = None,
    adapter_args: list[str] | None = None,
    preflight: bool = False,
    extra: str = "",
    paths: list[str] | None = None,
    ty_command: list[str] | None = None,
    ruff_command: list[str] | None = None,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text(source, encoding="utf-8")
    command = ["{python}", str(MOCK_ADAPTER), *(adapter_args or [])]
    command_json = toml_value(command)
    options_json = toml_value(options or {})
    paths_json = toml_value(paths or ["."])
    lines = [
        "[tool.pyprove]",
        f"backend = {json.dumps(backend)}",
        'cache_dir = ".pyprove/cache"',
        f"preflight = {str(preflight).lower()}",
        f"paths = {paths_json}",
        f"options = {options_json}",
    ]
    if ty_command is not None:
        lines.append(f"ty_command = {json.dumps(ty_command)}")
    if ruff_command is not None:
        lines.append(f"ruff_command = {json.dumps(ruff_command)}")
    lines += [
        "",
        f"[tool.pyprove.backends.{backend}]",
        f"command = {command_json}",
        "",
        extra,
    ]
    (root / "pyproject.toml").write_text("\n".join(lines), encoding="utf-8")
    return root


def run_cli(*args: str, cwd: Path | None = None, env: dict[str, str] | None = None) -> tuple[int, str, str]:
    merged_env = os.environ.copy()
    if env is not None:
        merged_env.update(env)
    completed = subprocess.run(
        [sys.executable, "-m", "pyprove", *args],
        cwd=cwd or REPO_ROOT,
        text=True,
        capture_output=True,
        check=False,
        env=merged_env,
    )
    return completed.returncode, completed.stdout, completed.stderr


@pytest.fixture
def simple_source() -> str:
    return (
        "from pyprove import ensures, requires\n\n"
        '@requires("x >= 0")\n'
        '@ensures("result >= x")\n'
        "def double(x: int) -> int:\n"
        "    return 2 * x\n"
    )


@pytest.fixture
def simple_project(tmp_path: Path, simple_source: str) -> Path:
    return write_project(tmp_path, simple_source)
