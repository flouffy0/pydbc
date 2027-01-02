"""Setup command: isolated pinned backend install and managed project config."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyprove.errors import ConfigError

SUPPORTED_BACKENDS = frozenset({"crosshair", "nagini", "touchstone"})
PROFILE_BACKENDS: dict[str, tuple[str, ...]] = {
    "proved": ("touchstone",),
    "falsify": ("crosshair",),
    "loops": ("nagini",),
    "all": ("touchstone", "nagini", "crosshair"),
}
TOUCHSTONE_PACKAGE = "touchstone-prover==1.62.0"
TOUCHSTONE_VERSION = "touchstone 1.62.0"
CROSSHAIR_PACKAGE = "crosshair-tool==0.0.119"
CROSSHAIR_VERSION = "0.0.119"
NAGINI_PACKAGE = "nagini==1.3.1"
NAGINI_VERSION = "1.3.1"
NAGINI_TIMEOUT_MS = 300_000
MANAGED_BEGIN = "# pyprove setup begin"
MANAGED_END = "# pyprove setup end"
UV_TIMEOUT_SECONDS = 600
VERSION_TIMEOUT_SECONDS = 60


def _load_pyproject(path: Path) -> tuple[str, dict[str, Any]]:
    if not path.is_file():
        return "", {}
    text = path.read_text(encoding="utf-8")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        msg = f"cannot parse {path}: {exc}"
        raise ConfigError(msg, code="PYPROVE-SETUP-CONFIG") from exc
    return text, data


def _has_tool_pyprove(data: dict[str, Any]) -> bool:
    tool = data.get("tool")
    return isinstance(tool, dict) and "pyprove" in tool


def _is_managed_block_only(text: str, data: dict[str, Any]) -> bool:
    if not _has_tool_pyprove(data):
        return True
    start = text.find(MANAGED_BEGIN)
    if start == -1:
        return False
    end = text.find(MANAGED_END, start + len(MANAGED_BEGIN))
    if end == -1:
        return False
    remainder = text[:start] + text[end + len(MANAGED_END) :]
    try:
        remainder_data = tomllib.loads(remainder)
    except tomllib.TOMLDecodeError:
        return False
    return not _has_tool_pyprove(remainder_data)


def _validate_config(root: Path) -> None:
    pyproject = root / "pyproject.toml"
    text, data = _load_pyproject(pyproject)
    if _is_managed_block_only(text, data):
        return
    msg = (
        f"{pyproject} contains an existing [tool.pyprove] table that is not managed by pyprove setup; "
        "refusing to modify it"
    )
    raise ConfigError(msg, code="PYPROVE-SETUP-CONFIG")


def _resolve_uv() -> Path:
    override = os.environ.get("PYPROVE_UV", "")
    if override:
        candidate = Path(override)
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return candidate
        msg = f"PYPROVE_UV does not name an executable file: {override}"
        raise ConfigError(msg, code="PYPROVE-SETUP-UV")
    found = shutil.which("uv")
    if found is None:
        msg = "uv executable not found on PATH; install uv or set PYPROVE_UV to its absolute path"
        raise ConfigError(msg, code="PYPROVE-SETUP-UV")
    return Path(found)


def _run_uv(uv: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        completed = subprocess.run(  # noqa: S603 - uv is explicitly configured or resolved from PATH
            [str(uv), *args],
            check=False,
            capture_output=True,
            text=True,
            timeout=UV_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        msg = f"cannot run uv {' '.join(args)}: {exc}"
        raise ConfigError(msg, code="PYPROVE-SETUP-UV") from exc
    if completed.returncode:
        detail = (completed.stderr or completed.stdout).strip()
        msg = f"uv {' '.join(args)} failed with exit {completed.returncode}: {detail}"
        raise ConfigError(msg, code="PYPROVE-SETUP-UV")
    return completed


def _verify_touchstone(exe: Path) -> Path:
    if not exe.is_file():
        msg = f"touchstone executable not found at {exe} after installing {TOUCHSTONE_PACKAGE}"
        raise ConfigError(msg, code="PYPROVE-SETUP-VERSION")
    try:
        completed = subprocess.run(  # noqa: S603 - absolute executable path from uv tool bin
            [str(exe), "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=VERSION_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        msg = f"cannot run {exe} --version: {exc}"
        raise ConfigError(msg, code="PYPROVE-SETUP-VERSION") from exc
    output = completed.stdout.strip()
    if completed.returncode or output != TOUCHSTONE_VERSION:
        msg = (
            f"expected {exe} to report {TOUCHSTONE_VERSION!r}, "
            f"got exit {completed.returncode} and {output or '<no output>'!r}"
        )
        raise ConfigError(msg, code="PYPROVE-SETUP-VERSION")
    return exe


def _tool_bin_dir(uv: Path) -> Path:
    completed = _run_uv(uv, ["tool", "dir", "--bin"])
    bin_dir = completed.stdout.strip()
    if not bin_dir:
        msg = "uv tool dir --bin returned an empty directory"
        raise ConfigError(msg, code="PYPROVE-SETUP-UV")
    return Path(bin_dir)


def _install_touchstone(uv: Path) -> Path:
    _run_uv(uv, ["tool", "install", "--force", TOUCHSTONE_PACKAGE])
    return _verify_touchstone(_tool_bin_dir(uv) / "touchstone")


def _verify_crosshair(uv: Path, exe: Path) -> Path:
    if not exe.is_file():
        msg = f"crosshair executable not found at {exe} after installing {CROSSHAIR_PACKAGE}"
        raise ConfigError(msg, code="PYPROVE-SETUP-VERSION")
    completed = _run_uv(uv, ["tool", "list"])
    expected = f"crosshair-tool v{CROSSHAIR_VERSION}"
    reported = {line.strip() for line in completed.stdout.splitlines()}
    if expected not in reported:
        msg = (
            f"expected uv tool list to report {expected!r} after installing {CROSSHAIR_PACKAGE}, "
            f"got {completed.stdout.strip()!r}"
        )
        raise ConfigError(msg, code="PYPROVE-SETUP-VERSION")
    return exe


def _install_crosshair(uv: Path) -> Path:
    _run_uv(uv, ["tool", "install", "--force", CROSSHAIR_PACKAGE])
    return _verify_crosshair(uv, _tool_bin_dir(uv) / "crosshair")


def _verify_nagini(uv: Path, exe: Path) -> Path:
    if not exe.is_file():
        msg = f"nagini executable not found at {exe} after installing {NAGINI_PACKAGE}"
        raise ConfigError(msg, code="PYPROVE-SETUP-VERSION")
    completed = _run_uv(uv, ["tool", "list"])
    expected = f"nagini v{NAGINI_VERSION}"
    reported = {line.strip() for line in completed.stdout.splitlines()}
    if expected not in reported:
        msg = (
            f"expected uv tool list to report {expected!r} after installing {NAGINI_PACKAGE}, "
            f"got {completed.stdout.strip()!r}"
        )
        raise ConfigError(msg, code="PYPROVE-SETUP-VERSION")
    return exe


def _verify_java_runtime() -> None:
    java = shutil.which("java")
    if java is None:
        msg = (
            "Java runtime not found on PATH; Nagini needs Java (JDK 17 or newer). "
            "Install a Java runtime and rerun pyprove setup --backend nagini"
        )
        raise ConfigError(msg, code="PYPROVE-SETUP-NAGINI")
    try:
        completed = subprocess.run(  # noqa: S603 - java is resolved from PATH by the setup command
            [java, "-version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=VERSION_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        msg = f"cannot run Java runtime {java}: {exc}; install a working Java runtime (JDK 17 or newer)"
        raise ConfigError(msg, code="PYPROVE-SETUP-NAGINI") from exc
    if completed.returncode:
        detail = (completed.stderr or completed.stdout).strip()
        msg = (
            f"Java runtime {java} -version failed with exit {completed.returncode}: {detail}; "
            "install a working Java runtime (JDK 17 or newer)"
        )
        raise ConfigError(msg, code="PYPROVE-SETUP-NAGINI")


def _install_nagini(uv: Path) -> Path:
    _verify_java_runtime()
    _run_uv(uv, ["tool", "install", "--force", "--python", "3.13", NAGINI_PACKAGE])
    return _verify_nagini(uv, _tool_bin_dir(uv) / "nagini")


@dataclass(frozen=True, slots=True)
class _InstalledBackend:
    """One installed backend ready to be written into the managed config block."""

    backend_id: str
    adapter: str
    executable: Path
    extra_args: tuple[str, ...] = ()
    timeout_ms: int | None = None


def _backend_table(entry: _InstalledBackend) -> str:
    command = json.dumps([str(entry.executable), *entry.extra_args])
    timeout_line = "" if entry.timeout_ms is None else f"timeout_ms = {entry.timeout_ms}\n"
    return (
        f"[tool.pyprove.backends.{entry.backend_id}]\n"
        f'command = ["{entry.adapter}"]\n'
        f"options = {{ {entry.backend_id}_command = {command} }}\n"
        f"{timeout_line}"
    )


def _managed_block(entries: tuple[_InstalledBackend, ...]) -> str:
    backend_ids = [entry.backend_id for entry in entries]
    backend_value = json.dumps(backend_ids[0] if len(backend_ids) == 1 else backend_ids)
    header = (
        f'{MANAGED_BEGIN}\n[tool.pyprove]\nbackend = {backend_value}\ncache_dir = ".pyprove/cache"\npaths = ["."]\n'
    )
    tables = "\n".join(_backend_table(entry) for entry in entries)
    return f"{header}\n{tables}\n{MANAGED_END}\n"


def _managed_span(text: str) -> tuple[int, int] | None:
    start = text.find(MANAGED_BEGIN)
    if start == -1 or (start and text[start - 1] != "\n"):
        return None
    end = text.find(MANAGED_END, start + len(MANAGED_BEGIN))
    if end == -1:
        return None
    line_end = text.find("\n", end)
    stop = len(text) if line_end == -1 else line_end + 1
    return start, stop


def _write_managed_config(root: Path, block: str) -> None:
    pyproject = root / "pyproject.toml"
    text = pyproject.read_text(encoding="utf-8") if pyproject.is_file() else ""
    span = _managed_span(text)
    if span is None:
        prefix = text
        if prefix and not prefix.endswith("\n"):
            prefix += "\n"
        if prefix and not prefix.endswith("\n\n"):
            prefix += "\n"
        result = prefix + block
    else:
        start, stop = span
        result = text[:start] + block + text[stop:]
    pyproject.write_text(result, encoding="utf-8")


def _resolve_backends(backend: str | None, profile: str | None) -> tuple[str, ...]:
    if backend is not None and profile is not None:
        msg = "--backend and --profile are mutually exclusive; pass only one"
        raise ConfigError(msg, code="PYPROVE-SETUP-ARGS")
    if profile is not None:
        selected = PROFILE_BACKENDS.get(profile)
        if selected is None:
            known = ", ".join(sorted(PROFILE_BACKENDS))
            msg = f"unknown setup profile {profile!r}; supported profiles: {known}"
            raise ConfigError(msg, code="PYPROVE-SETUP-ARGS")
        return selected
    if backend is not None:
        if backend not in SUPPORTED_BACKENDS:
            known = ", ".join(sorted(SUPPORTED_BACKENDS))
            msg = f"unknown setup backend {backend!r}; supported backends: {known}"
            raise ConfigError(msg, code="PYPROVE-SETUP-BACKEND")
        return (backend,)
    return ()


def _install_backend(uv: Path, backend: str) -> _InstalledBackend:
    if backend == "touchstone":
        return _InstalledBackend("touchstone", "pyprove-adapter-touchstone", _install_touchstone(uv))
    if backend == "crosshair":
        return _InstalledBackend(
            "crosshair", "pyprove-adapter-crosshair", _install_crosshair(uv), extra_args=("check",)
        )
    if backend == "nagini":
        return _InstalledBackend(
            "nagini",
            "pyprove-adapter-nagini",
            _install_nagini(uv),
            timeout_ms=NAGINI_TIMEOUT_MS,
        )
    msg = f"no setup installer for backend {backend!r}"
    raise ConfigError(msg, code="PYPROVE-SETUP-BACKEND")


def run_setup(
    root: Path,
    *,
    backend: str | None = None,
    profile: str | None = None,
    check: bool = False,
) -> int:
    """Install and configure the selected backend or profile, or validate setup arguments."""
    selected = _resolve_backends(backend, profile)
    _validate_config(root)
    if check or not selected:
        return 0
    uv = _resolve_uv()
    installed = tuple(_install_backend(uv, backend_id) for backend_id in selected)
    _write_managed_config(root, _managed_block(installed))
    return 0
