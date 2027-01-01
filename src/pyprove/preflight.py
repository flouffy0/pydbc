"""Run configured ruff and ty preflight checks, including generated predicates."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pyprove.diagnostics import Diagnostic
from pyprove.predicates import generate_for_manifest

if TYPE_CHECKING:
    from pyprove.config import Config
    from pyprove.manifest import Manifest


@dataclass(frozen=True, slots=True)
class PreflightResult:
    """Aggregated preflight tool status, versions and diagnostics."""

    ok: bool
    tool: str
    command: tuple[str, ...]
    version: str
    diagnostics: tuple[Diagnostic, ...]
    stdout: str = ""
    stderr: str = ""


def _run(command: list[str], root: Path, timeout_ms: int) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - external tools are configured by the user
        command,
        cwd=root,
        text=True,
        capture_output=True,
        timeout=timeout_ms / 1000.0,
        check=False,
    )


def tool_version(command: tuple[str, ...], root: Path) -> str:
    """Return the version string reported by a configured tool."""
    if not command:
        return "unknown"
    executable = command[0]
    resolved = shutil.which(executable)
    if resolved is None:
        return "missing"
    try:
        completed = _run([resolved, "--version"], root, 10_000)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    output = (completed.stdout or completed.stderr).strip().splitlines()
    return output[0].strip() if output else "unknown"


def _run_gate(
    tool: str,
    command: tuple[str, ...],
    root: Path,
    timeout_ms: int,
    extra: tuple[str, ...] = (),
) -> PreflightResult:
    executable = shutil.which(command[0]) if command else None
    if executable is None:
        diagnostic = Diagnostic(
            code=f"PYPROVE-PREFLIGHT-{tool.upper()}-MISSING",
            message=f"{tool} executable {command[0] if command else '(empty)'!r} was not found on PATH",
        )
        return PreflightResult(ok=False, tool=tool, command=command, version="missing", diagnostics=(diagnostic,))
    full_command = [executable, *command[1:], *extra]
    try:
        completed = _run(full_command, root, timeout_ms)
    except subprocess.TimeoutExpired:
        diagnostic = Diagnostic(code=f"PYPROVE-PREFLIGHT-{tool.upper()}-TIMEOUT", message=f"{tool} timed out")
        return PreflightResult(
            ok=False,
            tool=tool,
            command=tuple(full_command),
            version=tool_version(command, root),
            diagnostics=(diagnostic,),
        )
    except OSError as exc:
        diagnostic = Diagnostic(
            code=f"PYPROVE-PREFLIGHT-{tool.upper()}-ERROR", message=f"{tool} failed to launch: {exc}"
        )
        return PreflightResult(
            ok=False,
            tool=tool,
            command=tuple(full_command),
            version=tool_version(command, root),
            diagnostics=(diagnostic,),
        )
    diagnostics: list[Diagnostic] = []
    if completed.returncode != 0:
        message = (
            (completed.stdout or "").strip()
            or (completed.stderr or "").strip()
            or f"{tool} exited with {completed.returncode}"
        )
        diagnostics.append(Diagnostic(code=f"PYPROVE-PREFLIGHT-{tool.upper()}-FAIL", message=message[:4000]))
    return PreflightResult(
        ok=completed.returncode == 0,
        tool=tool,
        command=tuple(full_command),
        version=tool_version(command, root),
        diagnostics=tuple(diagnostics),
        stdout=completed.stdout,
        stderr=completed.stderr,
    )


def generate_predicate_files(manifest: Manifest, directory: Path) -> list[Path]:
    """Write generated predicate modules below directory and return their paths."""
    directory.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for generated in generate_for_manifest(manifest):
        source = generated.source
        path = directory / generated.filename
        path.write_text(source, encoding="utf-8")
        paths.append(path)
    return sorted(paths)


def run_preflight(manifest: Manifest, config: Config) -> PreflightResult:
    """Run all configured preflight checks for a manifest."""
    if not config.preflight:
        return PreflightResult(ok=True, tool="preflight", command=(), version="disabled", diagnostics=())
    results: list[PreflightResult] = []
    results.append(_run_gate("ruff", config.ruff_command, config.root, config.timeout_ms))
    results.append(_run_gate("ty", config.ty_command, config.root, config.timeout_ms))
    if manifest.functions:
        with tempfile.TemporaryDirectory(prefix="pyprove-predicates-") as raw:
            generated_dir = Path(raw)
            generate_predicate_files(manifest, generated_dir)
            for result in (
                _run_gate(
                    "ty",
                    config.ty_command,
                    config.root,
                    config.timeout_ms,
                    extra=(str(generated_dir),),
                ),
                _run_gate(
                    "ruff",
                    config.ruff_command,
                    config.root,
                    config.timeout_ms,
                    extra=(str(generated_dir),),
                ),
            ):
                sanitized = tuple(
                    replace(diagnostic, message=diagnostic.message.replace(str(generated_dir), "<generated>"))
                    for diagnostic in result.diagnostics
                )
                results.append(replace(result, diagnostics=sanitized))
    diagnostics = tuple(diagnostic for result in results for diagnostic in result.diagnostics)
    versions = {result.tool: result.version for result in results}
    version = "; ".join(f"{tool}={value}" for tool, value in sorted(versions.items()))
    return PreflightResult(
        ok=all(result.ok for result in results),
        tool="preflight",
        command=tuple(command for result in results for command in result.command),
        version=version,
        diagnostics=diagnostics,
    )


def preflight_summary(result: PreflightResult) -> dict[str, Any]:
    """Return the JSON-serializable summary of a preflight result."""
    return {
        "ok": result.ok,
        "tool": result.tool,
        "command": list(result.command),
        "version": result.version,
        "diagnostics": [diagnostic.to_dict() for diagnostic in result.diagnostics],
    }
