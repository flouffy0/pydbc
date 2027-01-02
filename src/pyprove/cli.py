"""Command-line interface for manifest, verify, diff and retirement commands."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

from pyprove import __version__
from pyprove.cache_clear import clear_cache
from pyprove.config import load_config
from pyprove.diff import diff_manifests, load_manifest_functions, parse_approvals, weakening_diagnostics
from pyprove.doctor import run_doctor
from pyprove.errors import ConfigError, PyproveError
from pyprove.extract import extract_project
from pyprove.init import run_init
from pyprove.manifest import build_manifest
from pyprove.report import resolve_color
from pyprove.retirement import load_retirement, validate_retirement
from pyprove.setup import run_setup
from pyprove.verify import VerifyOptions, run_verify

_SUBCOMMANDS = frozenset({"manifest", "verify", "diff", "retirement", "setup", "init", "doctor", "cache", "adapter"})
_TOP_LEVEL_INFORMATION = frozenset({"-h", "--help", "--version"})


def _parse_option(raw: str) -> tuple[str, Any]:
    if "=" not in raw:
        msg = f"--option expects KEY=VALUE, got {raw!r}"
        raise ConfigError(msg, code="PYPROVE-CLI-001")
    key, value = raw.split("=", 1)
    if not key:
        msg = "--option key must not be empty"
        raise ConfigError(msg, code="PYPROVE-CLI-001")
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        parsed = value
    return key, parsed


def _add_adapter_check(adapter: argparse.ArgumentParser) -> None:
    adapter_sub = adapter.add_subparsers(dest="adapter_command", required=True)
    adapter_check = adapter_sub.add_parser("check", help="validate adapter describe output against pyprove-adapter/1")
    adapter_check.add_argument("--format", choices=("human", "json"), default="human")
    adapter_check.add_argument(
        "adapter_argv", nargs=argparse.REMAINDER, metavar="COMMAND", help="adapter executable and arguments"
    )


def _build_parser() -> argparse.ArgumentParser:  # noqa: PLR0915 - one subcommand block per CLI command
    parser = argparse.ArgumentParser(
        prog="pyprove",
        description="Design-by-contract extraction and proof orchestration for typed Python",
        epilog="Running pyprove without a subcommand is equivalent to 'pyprove verify . --all'.",
    )
    parser.add_argument("--version", action="version", version=f"pyprove {__version__}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    manifest = subparsers.add_parser("manifest", help="extract canonical contracts without importing user code")
    manifest.add_argument("path", nargs="?", default=".")
    manifest.add_argument("--format", choices=("json", "human"), default="json")
    manifest.add_argument("--output")
    manifest.add_argument("--config")

    verify = subparsers.add_parser("verify", help="run preflight checks and backend proof obligations")
    verify.add_argument("path", nargs="?", default=".")
    verify.add_argument("--backend", action="append", default=[], metavar="BACKEND")
    verify.add_argument("--max-parallel", type=int)
    verify.add_argument("--fresh", action="store_true", help="bypass cache reads and re-prove")
    verify.add_argument("--no-cache", action="store_true", help="disable cache reads and writes")
    verify.add_argument("--cache-dir")
    verify.add_argument("--timeout-ms", type=int)
    verify.add_argument("--option", action="append", default=[], metavar="KEY=VALUE")
    verify.add_argument(
        "--require",
        choices=("proved", "no-counterexample"),
        default="proved",
        help="gate mode: proved requires complete proof evidence; no-counterexample accepts proved or no_counterexample without upgrading it",
    )
    verify.add_argument("--all", action="store_true", help="show proved obligations too")
    verify.add_argument("--format", choices=("human", "detailed", "json", "sarif"), default="human")
    verify.add_argument("--color", choices=("auto", "always", "never"), default="auto")
    verify.add_argument("--diagnostics", choices=("summary", "full"), default="full")
    verify.add_argument("--output")
    verify.add_argument("--function", action="append", default=[], metavar="ITEM_PATH")
    verify.add_argument("--no-preflight", action="store_true")
    verify.add_argument("--today", metavar="YYYY-MM-DD")

    diff = subparsers.add_parser("diff", help="compare a base manifest with the current project")
    diff.add_argument("path", nargs="?", default=".")
    diff.add_argument("--base", required=True, metavar="MANIFEST")
    diff.add_argument("--approvals", metavar="FILE")
    diff.add_argument("--format", choices=("json", "human"), default="human")
    diff.add_argument("--output")

    retirement = subparsers.add_parser("retirement", help="validate test-retirement records without deleting tests")
    retirement_sub = retirement.add_subparsers(dest="retirement_command", required=True)
    validate = retirement_sub.add_parser("validate", help="validate a pyprove.retirement.v1 record")
    validate.add_argument("file")
    validate.add_argument("--format", choices=("json", "human"), default="human")
    validate.add_argument("--output")

    init = subparsers.add_parser("init", help="scaffold a minimal pyprove project")
    init.add_argument("path", nargs="?", default=".")

    setup = subparsers.add_parser("setup", help="configure a proof backend in isolated tooling")
    setup.add_argument("path", nargs="?", default=".")
    setup_selection = setup.add_mutually_exclusive_group()
    setup_selection.add_argument("--backend", metavar="ID")
    setup_selection.add_argument("--profile", metavar="NAME")
    setup.add_argument("--check", action="store_true", help="validate setup without making changes")

    doctor = subparsers.add_parser("doctor", help="check configuration, backend adapter and cache directory")
    doctor.add_argument("path", nargs="?", default=".")
    doctor.add_argument("--format", choices=("human", "json"), default="human")
    cache = subparsers.add_parser("cache", help="manage the local verification cache")
    cache_sub = cache.add_subparsers(dest="cache_command", required=True)
    clear = cache_sub.add_parser("clear", help="remove the configured project cache directory")
    clear.add_argument("path", nargs="?", default=".")
    clear.add_argument("--format", choices=("human", "json"), default="human")

    _add_adapter_check(subparsers.add_parser("adapter", help="validate external adapter executables"))
    return parser


def _write_output(text: str, output: str | None) -> None:
    if output is not None and output != "":
        Path(output).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def _cmd_manifest(args: argparse.Namespace) -> int:
    config = load_config(args.path, config_file=args.config)
    extraction = extract_project(config.root, paths=config.paths)
    manifest = build_manifest(extraction)
    if manifest.has_errors:
        for diagnostic in manifest.diagnostics:
            where = (
                f"{diagnostic.path}:{diagnostic.line or 0}:{diagnostic.column or 0}"
                if diagnostic.path is not None and diagnostic.path != ""
                else "-"
            )
            sys.stderr.write(f"{diagnostic.code} {where}: {diagnostic.message}\n")
        return 2
    if args.format == "json":
        text = manifest.to_json() + "\n"
    else:
        lines = [
            f"manifest {manifest.schema} canonical={manifest.canonical_version} functions={len(manifest.functions)}"
        ]
        lines.extend(
            f"  {function.item_path} contracts={len(function.contracts)} supported={function.supported}"
            for function in manifest.functions
        )
        text = "\n".join(lines) + "\n"
    _write_output(text, args.output)
    return 0


def _cmd_verify(args: argparse.Namespace, *, default_all: bool = False) -> int:
    selected_backends = tuple(args.backend)
    complete_view = bool(args.all or default_all)
    options = VerifyOptions(
        root=Path(args.path),
        backend=selected_backends[0] if len(selected_backends) == 1 else None,
        backends=selected_backends if len(selected_backends) > 1 else (),
        max_parallel=args.max_parallel,
        fresh=args.fresh,
        no_cache=args.no_cache,
        cache_dir=args.cache_dir,
        timeout_ms=args.timeout_ms,
        options=dict(_parse_option(raw) for raw in args.option),
        functions=tuple(args.function),
        require=args.require,
        all=complete_view,
        format=args.format,
        preflight=not args.no_preflight,
        today=None if args.today is None else date.fromisoformat(args.today),
    )
    result = run_verify(options)
    view = "all" if complete_view else "unsatisfied"
    color = resolve_color(args.color, stream=sys.stdout)
    text = result.render(args.format, view=view, color=color)
    if args.format in {"human", "detailed"} and not text.endswith("\n"):
        text += "\n"
    _write_output(text, args.output)
    return result.exit_code


def _cmd_diff(args: argparse.Namespace) -> int:
    config = load_config(args.path)
    extraction = extract_project(config.root, paths=config.paths)
    manifest = build_manifest(extraction)
    if manifest.has_errors:
        raise ConfigError(
            "; ".join(f"{diagnostic.code}: {diagnostic.message}" for diagnostic in manifest.diagnostics),
            code="PYPROVE-DIFF-003",
        )
    old_functions = load_manifest_functions(args.base)
    changes = diff_manifests(old_functions, manifest.functions)
    approved: set[str] = set()
    if args.approvals:
        raw = json.loads(Path(args.approvals).read_text(encoding="utf-8"))
        approved = parse_approvals(raw)
    diagnostics = weakening_diagnostics(changes, approved)
    payload = {
        "schema": "pyprove.diff.v1",
        "changes": [
            {
                "kind": change.kind,
                "function_id": change.function_id,
                "clause_kind": change.clause_kind,
                "old": change.old,
                "new": change.new,
                "weakening": change.weakening,
            }
            for change in changes
        ],
        "weakening": [diagnostic.to_dict() for diagnostic in diagnostics],
        "approved": sorted(approved),
        "ok": not diagnostics,
    }
    if args.format == "json":
        text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    else:
        lines = [f"diff changes={len(changes)} weakening={len(diagnostics)}"]
        for change in changes:
            marker = "WEAKENS" if change.weakening else "change"
            lines.append(f"  {marker:7s} {change.function_id} {change.kind} {change.old!r} -> {change.new!r}")
        text = "\n".join(lines) + "\n"
    _write_output(text, args.output)
    return 1 if diagnostics else 0


def _cmd_retirement(args: argparse.Namespace) -> int:
    record = load_retirement(args.file)
    diagnostics = validate_retirement(record)
    if args.format == "json":
        text = (
            json.dumps(
                {"ok": not diagnostics, "diagnostics": [diagnostic.to_dict() for diagnostic in diagnostics]},
                sort_keys=True,
            )
            + "\n"
        )
    else:
        text = (
            "retirement valid\n"
            if not diagnostics
            else "retirement invalid\n"
            + "".join(f"  {diagnostic.code}: {diagnostic.message}\n" for diagnostic in diagnostics)
        )
    _write_output(text, args.output)
    return 1 if diagnostics else 0


def _cmd_init(args: argparse.Namespace) -> int:
    return run_init(Path(args.path))


def _cmd_setup(args: argparse.Namespace) -> int:
    return run_setup(Path(args.path), backend=args.backend, profile=args.profile, check=args.check)


def _cmd_doctor(args: argparse.Namespace) -> int:
    return run_doctor(Path(args.path), fmt=args.format)


def _cmd_cache(args: argparse.Namespace) -> int:
    return clear_cache(args.path, output_format=args.format)


def _cmd_adapter(args: argparse.Namespace) -> int:
    from pyprove.adapters.check import run_adapter_check  # noqa: PLC0415 - lazy import keeps adapters unloaded

    return run_adapter_check(args.adapter_argv, fmt=args.format)


def _normalize_argv(argv: list[str]) -> tuple[list[str], bool]:
    if argv and (argv[0] in _SUBCOMMANDS or argv[0] in _TOP_LEVEL_INFORMATION):
        return argv, False
    return ["verify", *argv], True


def main(argv: list[str] | None = None) -> int:
    """Parse arguments, dispatch a command and translate errors to exit codes."""
    parser = _build_parser()
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    normalized, defaulted = _normalize_argv(raw_argv)
    args = parser.parse_args(normalized)
    handlers = {
        "manifest": _cmd_manifest,
        "verify": _cmd_verify,
        "diff": _cmd_diff,
        "retirement": _cmd_retirement,
        "setup": _cmd_setup,
        "init": _cmd_init,
        "doctor": _cmd_doctor,
        "cache": _cmd_cache,
        "adapter": _cmd_adapter,
    }
    try:
        if args.command == "verify":
            return _cmd_verify(args, default_all=defaulted)
        return handlers[args.command](args)
    except PyproveError as exc:
        sys.stderr.write(f"pyprove error [{exc.code}]: {exc}\n")
        return exc.exit_code
    except (OSError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"pyprove error [PYPROVE-IO]: {exc}\n")
        return 2
    return 2


def main_entry() -> None:
    """Run main and exit the process with its return code."""
    raise SystemExit(main())
