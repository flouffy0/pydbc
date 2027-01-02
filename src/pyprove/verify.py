"""End-to-end verification orchestration over extraction, preflight and adapters."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pyprove.cache import CacheStore
from pyprove.config import Config, load_config
from pyprove.diagnostics import Diagnostic
from pyprove.digest import canonical_json
from pyprove.errors import ConfigError, ExtractionError, PreflightError, ProtocolError, PyproveError
from pyprove.extract import extract_project
from pyprove.key import adapter_fingerprint, build_cache_key
from pyprove.manifest import Manifest, build_manifest
from pyprove.orchestrate import aggregate_attempts
from pyprove.policy import apply_baseline, load_baseline
from pyprove.preflight import PreflightResult, run_preflight
from pyprove.protocol import (
    AdapterDescriptor,
    build_verify_request,
    describe_adapter,
    parse_verify_result,
    run_adapter_requests,
)
from pyprove.report import build_report_dict, render_detailed, render_human, render_json, render_sarif
from pyprove.rules import RuleEvaluation, evaluate_rules
from pyprove.status import Evidence, GateResult, Status, evaluate_gate
from pyprove.vacuity import spec_strength_diagnostics

if TYPE_CHECKING:
    from pyprove.models import FunctionRecord


_GATE_MODES = frozenset({"proved", "no-counterexample"})


@dataclass(frozen=True, slots=True)
class VerifyOptions:
    """Inputs controlling one verify invocation."""

    root: Path = Path()
    backend: str | None = None
    backends: tuple[str, ...] = ()
    max_parallel: int | None = None
    fresh: bool = False
    no_cache: bool = False
    cache_dir: str | Path | None = None
    timeout_ms: int | None = None
    options: dict[str, Any] = field(default_factory=dict)
    functions: tuple[str, ...] = ()
    require: str = "proved"
    all: bool = False
    format: str = "human"
    preflight: bool = True
    today: date | None = None

    def __post_init__(self) -> None:
        """Reject unknown gate modes at construction time."""
        if self.require not in _GATE_MODES:
            msg = f"unsupported require value: {self.require!r}"
            raise ConfigError(msg, code="PYPROVE-CONFIG-001")


@dataclass(slots=True)
class VerifyResult:
    """Complete result of one verification invocation."""

    config: Config
    manifest: Manifest
    evidences: tuple[Evidence, ...]
    gate: GateResult
    rules: RuleEvaluation
    preflight: PreflightResult | None
    selected_functions: tuple[str, ...]
    adapter_spawns: int = 0
    cache_hits: int = 0
    fresh_obligations: int = 0
    baseline_suppressed: tuple[Diagnostic, ...] = ()

    @property
    def passed(self) -> bool:
        """Return whether gate, rules and preflight all passed."""
        return self.gate.passed and self.rules.passed and (self.preflight is None or self.preflight.ok)

    @property
    def exit_code(self) -> int:
        """Return 0 for a passing result and 1 otherwise."""
        return 0 if self.passed else 1

    def report_dict(self, *, view: str | None = None) -> dict[str, Any]:
        """Return the report mapping for the requested view."""
        return build_report_dict(
            self, view=view or ("all" if self.gate.total and not self.gate.unsatisfied else "unsatisfied")
        )

    def render(self, fmt: str, *, view: str = "unsatisfied", color: bool = False, width: int | None = None) -> str:
        """Render the result in json, sarif or human format."""
        if fmt == "json":
            return render_json(self, view=view)
        if fmt == "sarif":
            return render_sarif(self, view=view)
        if fmt == "human":
            return render_human(self, view=view, color=color, width=width)
        if fmt == "detailed":
            return render_detailed(self, view=view, color=color, width=width)
        msg = f"unknown output format {fmt!r}"
        raise ConfigError(msg, code="PYPROVE-CONFIG-007")


def _error_evidence(
    record: FunctionRecord, message: str, descriptor: AdapterDescriptor | None = None, backend_id: str = "unknown"
) -> Evidence:
    adapter_id = descriptor.adapter_id if descriptor else "unknown"
    adapter_version = descriptor.adapter_version if descriptor else "unknown"
    backend_version = "unknown"
    solver_id = None
    solver_version = None
    translation_id = "unknown"
    if descriptor is not None:
        translation_id = str(descriptor.capability("translation_id"))
        for backend in descriptor.backends:
            if backend.id == backend_id:
                backend_version = backend.version
                solver_id = backend.solver_id
                solver_version = backend.solver_version
                break
    return Evidence(
        obligation_id=record.obligation_id,
        contract_id=record.obligation_id,
        contract_ids=record.contract_ids(),
        contract_digest=record.bundle_digest,
        adapter_id=adapter_id,
        adapter_version=adapter_version,
        backend_id=backend_id,
        backend_version=backend_version,
        solver_id=solver_id,
        solver_version=solver_version,
        translation_id=translation_id,
        status=Status.ERROR,
        diagnostics=(
            Diagnostic(
                code="PYPROVE-PROTOCOL-ERROR",
                message=message,
                path=record.path,
                line=record.line,
                column=record.column,
                function_id=record.item_path,
                obligation_id=record.obligation_id,
            ),
        ),
        provenance="fresh",
        item_path=record.item_path,
    )


def _unsupported_evidence(  # noqa: PLR0913 - evidence context
    record: FunctionRecord,
    descriptor: AdapterDescriptor,
    backend_id: str,
    options: dict[str, Any],
    *,
    code: str = "PYPROVE-UNSUPPORTED",
    reason: str | None = None,
) -> Evidence:
    backend = descriptor.backend(backend_id)
    return Evidence(
        obligation_id=record.obligation_id,
        contract_id=record.obligation_id,
        contract_ids=record.contract_ids(),
        contract_digest=record.bundle_digest,
        adapter_id=descriptor.adapter_id,
        adapter_version=descriptor.adapter_version,
        backend_id=backend.id,
        backend_version=backend.version,
        solver_id=backend.solver_id,
        solver_version=backend.solver_version,
        translation_id=str(descriptor.capability("translation_id")),
        status=Status.UNSUPPORTED,
        diagnostics=(
            Diagnostic(
                code=code,
                message=reason or record.unsupported_reason or "outside the v2 supported subset",
                path=record.path,
                line=record.line,
                column=record.column,
                function_id=record.item_path,
                obligation_id=record.obligation_id,
            ),
        ),
        provenance="fresh",
        item_path=record.item_path,
        options=options,
    )


def _today_from(options: VerifyOptions) -> date:
    if options.today is not None:
        return options.today
    raw = os.environ.get("PYPROVE_TODAY")
    if raw is not None and raw != "":
        try:
            return date.fromisoformat(raw)
        except ValueError as exc:
            msg = "PYPROVE_TODAY must be YYYY-MM-DD"
            raise ConfigError(msg, code="PYPROVE-CONFIG-008") from exc
    return datetime.now(UTC).date()


def _select_functions(manifest: Manifest, filters: tuple[str, ...]) -> tuple[FunctionRecord, ...]:
    if not filters:
        return manifest.functions
    known = {record.item_path for record in manifest.functions}
    unknown = sorted(item for item in filters if item not in known)
    if unknown:
        available = (
            ", ".join(sorted(record.item_path for record in manifest.functions if record.has_contracts)) or "(none)"
        )
        msg = f"unknown function(s): {', '.join(unknown)}; available contracted functions: {available}"
        raise ConfigError(
            msg,
            code="PYPROVE-CONFIG-009",
        )
    selected = set(filters)
    return tuple(record for record in manifest.functions if record.item_path in selected)


def _scope_manifest(manifest: Manifest, selected_records: tuple[FunctionRecord, ...]) -> Manifest:
    return Manifest(
        schema=manifest.schema,
        canonical_version=manifest.canonical_version,
        functions=selected_records,
        diagnostics=manifest.diagnostics,
        files=manifest.files,
        closure_digest=manifest.closure_digest,
        declarations_digest=manifest.declarations_digest,
        static_closed=manifest.static_closed,
        classes=manifest.classes,
        contract_version=manifest.contract_version,
    )


def _run_preflight_if_enabled(scoped_manifest: Manifest, config: Config) -> PreflightResult | None:
    if not config.preflight:
        return None
    preflight = run_preflight(scoped_manifest, config)
    if not preflight.ok:
        message = "; ".join(f"{diagnostic.code}: {diagnostic.message}" for diagnostic in preflight.diagnostics)
        raise PreflightError(message or "ty/ruff preflight failed")
    return preflight


@dataclass(slots=True)
class _AdapterContext:
    config: Config
    options: VerifyOptions
    backend_id: str
    backend_command: tuple[str, ...]
    effective_options: dict[str, Any]
    timeout_ms: int
    cache: CacheStore
    cache_reads: bool
    cache_writes: bool
    fingerprint: str
    adapter_spawns: int = 0


def _adapter_context(
    config: Config,
    options: VerifyOptions,
    record: FunctionRecord | None = None,
    *,
    backend_id: str | None = None,
) -> _AdapterContext:
    target = record.target if record is not None else None
    selected = (
        backend_id
        if backend_id is not None
        else target.backend
        if target is not None and target.backend is not None
        else config.backend_config(options.backend).id
    )
    backend_id = selected
    backend_config = config.backend_config(backend_id)
    effective_options = config.effective_options(backend_id, options.options)
    if target is not None:
        effective_options.update(target.options_dict())
    timeout_ms = (
        target.timeout_ms
        if target is not None and target.timeout_ms is not None
        else config.effective_timeout(backend_id, options.timeout_ms)
    )
    return _AdapterContext(
        config=config,
        options=options,
        backend_id=backend_id,
        backend_command=backend_config.command,
        effective_options=effective_options,
        timeout_ms=timeout_ms,
        cache=CacheStore(config.cache_dir),
        cache_reads=not options.no_cache and not options.fresh,
        cache_writes=not options.no_cache,
        fingerprint=adapter_fingerprint(backend_config.command, config.root),
    )


def _candidate_backend_ids(config: Config, record: FunctionRecord) -> tuple[str, ...]:
    target = record.target
    if target is not None:
        if target.backends:
            return target.backends
        if target.backend is not None:
            return (target.backend,)
    candidates = config.candidate_backend_ids()
    if not candidates:
        config.backend_config()
    return candidates


@dataclass(slots=True)
class _GroupInput:
    ctx: _AdapterContext
    entries: list[tuple[FunctionRecord, int]]
    manifest: Manifest
    preflight: PreflightResult | None


def _execute_group(task: _GroupInput) -> tuple[_AdapterContext, list[tuple[FunctionRecord, int, Evidence]]]:
    ctx = task.ctx
    descriptor, descriptor_error = _resolve_descriptor(ctx)
    if descriptor_error is not None or descriptor is None:
        message = descriptor_error or "adapter describe failed"
        return ctx, [
            (record, index, _error_evidence(record, message, descriptor, ctx.backend_id))
            for record, index in task.entries
        ]
    selected = tuple(record for record, _index in task.entries)
    evidences = _verify_selected(ctx, task.manifest, descriptor, task.preflight, selected)
    return ctx, [(record, index, evidences[record.obligation_id]) for record, index in task.entries]


def _run_group_tasks(
    tasks: list[_GroupInput], *, max_parallel: int
) -> list[tuple[_AdapterContext, list[tuple[FunctionRecord, int, Evidence]]]]:
    if len(tasks) <= 1 or max_parallel <= 1:
        return [_execute_group(task) for task in tasks]
    workers = max(1, min(max_parallel, len(tasks)))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="pyprove") as pool:
        futures = [pool.submit(_execute_group, task) for task in tasks]
        return [future.result() for future in futures]


def _resolve_descriptor(ctx: _AdapterContext) -> tuple[AdapterDescriptor | None, str | None]:
    if ctx.cache_reads:
        cached_descriptor = ctx.cache.read_descriptor(ctx.fingerprint)
        if cached_descriptor is not None:
            try:
                return AdapterDescriptor.from_dict(cached_descriptor), None
            except ProtocolError:
                pass
    try:
        descriptor = describe_adapter(ctx.backend_command, ctx.config.root, timeout_ms=ctx.timeout_ms)
    except PyproveError as exc:
        return None, str(exc)
    ctx.adapter_spawns += 1
    if ctx.cache_writes:
        ctx.cache.write_descriptor(ctx.fingerprint, descriptor.to_dict())
    return descriptor, None


def _cached_hit(cached: Evidence | None, record: FunctionRecord) -> Evidence | None:
    if (
        cached is None
        or cached.obligation_id != record.obligation_id
        or cached.contract_digest != record.bundle_digest
        or cached.status is not Status.PROVED
        or cached.guarantee_scope is None
        or not cached.guarantee_scope.is_complete()
        or cached.bounds not in (None, {})
        or cached.assumptions
        or cached.trusted_items
    ):
        return None
    return replace(cached, provenance="cache")


def _collect_cache_hits(
    ctx: _AdapterContext,
    manifest: Manifest,
    descriptor: AdapterDescriptor,
    supported: list[FunctionRecord],
    ty_version: str,
) -> tuple[dict[str, Evidence], dict[str, str], list[FunctionRecord]]:
    evidences: dict[str, Evidence] = {}
    keys: dict[str, str] = {}
    misses: list[FunctionRecord] = []
    modular_capability = bool(descriptor.capability("modular_callee_contracts"))
    for record in supported:
        key = build_cache_key(
            record,
            manifest,
            descriptor,
            ctx.backend_id,
            ctx.effective_options,
            modular=modular_capability,
            static_closed=manifest.static_closed,
            adapter_digest=ctx.fingerprint,
            ty_version=ty_version,
        )
        keys[record.obligation_id] = key
        hit = _cached_hit(ctx.cache.read_entry(key), record) if ctx.cache_reads else None
        if hit is not None:
            evidences[record.obligation_id] = hit
        else:
            misses.append(record)
    return evidences, keys, misses


def _run_fresh_batch(
    ctx: _AdapterContext,
    misses: list[FunctionRecord],
    descriptor: AdapterDescriptor,
) -> tuple[list[Evidence], str | None]:
    request = build_verify_request(
        misses,
        root=ctx.config.root,
        options=ctx.effective_options,
        fresh=ctx.options.fresh,
        run_dir=ctx.config.cache_dir / "run",
    )
    try:
        ctx.adapter_spawns += 1
        raw_results = run_adapter_requests(
            ctx.backend_command,
            ctx.config.root,
            [request],
            timeout_ms=ctx.timeout_ms,
        )
        fresh = parse_verify_result(
            raw_results[0],
            misses,
            descriptor,
            ctx.backend_id,
            ctx.effective_options,
        )
    except PyproveError as exc:
        return [], str(exc)
    return fresh, None


def _verify_selected(
    ctx: _AdapterContext,
    manifest: Manifest,
    descriptor: AdapterDescriptor,
    preflight: PreflightResult | None,
    selected_records: tuple[FunctionRecord, ...],
) -> dict[str, Evidence]:
    evidences: dict[str, Evidence] = {}
    supported: list[FunctionRecord] = []
    declared = descriptor.capability("v2_features")
    declared_features = set(declared) if isinstance(declared, list) else set()
    for record in selected_records:
        if not record.has_contracts:
            continue
        if not record.supported:
            evidences[record.obligation_id] = _unsupported_evidence(
                record, descriptor, ctx.backend_id, ctx.effective_options
            )
            continue
        missing = sorted(record.required_features - declared_features)
        if missing:
            evidences[record.obligation_id] = _unsupported_evidence(
                record,
                descriptor,
                ctx.backend_id,
                ctx.effective_options,
                code="PYPROVE-UNSUPPORTED-CAPABILITY",
                reason=(f"backend {ctx.backend_id!r} does not declare v2 feature(s): " + ", ".join(missing)),
            )
            continue
        supported.append(record)
    ty_version = preflight.version if preflight is not None else "disabled"
    hits, keys, misses = _collect_cache_hits(ctx, manifest, descriptor, supported, ty_version)
    evidences.update(hits)
    if not misses:
        return evidences
    fresh, error = _run_fresh_batch(ctx, misses, descriptor)
    if error is not None:
        for record in misses:
            evidences[record.obligation_id] = _error_evidence(record, error, descriptor, ctx.backend_id)
        return evidences
    for evidence in fresh:
        evidences[evidence.obligation_id] = evidence
        if ctx.cache_writes and evidence.status is not Status.ERROR:
            ctx.cache.write_entry(keys[evidence.obligation_id], evidence)
    return evidences


def _run_candidates(
    config: Config,
    options: VerifyOptions,
    manifest: Manifest,
    preflight: PreflightResult | None,
    contracted: list[FunctionRecord],
) -> tuple[dict[str, Evidence], int]:
    groups: dict[tuple[str, int, str], tuple[_AdapterContext, list[tuple[FunctionRecord, int]]]] = {}
    candidate_ids: dict[str, tuple[str, ...]] = {}
    for record in contracted:
        ids = _candidate_backend_ids(config, record)
        candidate_ids[record.obligation_id] = ids
        for index, candidate in enumerate(ids):
            ctx = _adapter_context(config, options, record, backend_id=candidate)
            key = (ctx.backend_id, ctx.timeout_ms, canonical_json(ctx.effective_options))
            if key not in groups:
                groups[key] = (ctx, [])
            groups[key][1].append((record, index))
    evidences_by_id: dict[str, Evidence] = {}
    total_spawns = 0
    if groups:
        tasks = [
            _GroupInput(ctx=ctx, entries=entries, manifest=manifest, preflight=preflight)
            for ctx, entries in groups.values()
        ]
        results = _run_group_tasks(tasks, max_parallel=config.max_parallel)
        attempts_by_obligation: dict[str, dict[int, Evidence]] = {record.obligation_id: {} for record in contracted}
        for ctx, entries in results:
            total_spawns += ctx.adapter_spawns
            for record, index, attempt in entries:
                attempts_by_obligation[record.obligation_id][index] = attempt
        for record in contracted:
            ordered_attempts: list[Evidence] = []
            for index, candidate in enumerate(candidate_ids[record.obligation_id]):
                attempt = attempts_by_obligation[record.obligation_id].get(index)
                if attempt is None:
                    message = f"backend {candidate!r} produced no attempt for {record.obligation_id}"
                    attempt = _error_evidence(record, message, None, candidate)
                ordered_attempts.append(attempt)
            evidences_by_id[record.obligation_id] = aggregate_attempts(record, tuple(ordered_attempts))
    else:
        default_context = _adapter_context(config, options)
        _resolve_descriptor(default_context)
        total_spawns += default_context.adapter_spawns
    return evidences_by_id, total_spawns


def _cache_summary(evidences: tuple[Evidence, ...]) -> tuple[int, int]:
    cache_hits = 0
    fresh_obligations = 0
    for evidence in evidences:
        attempts = evidence.attempts or (evidence,)
        cache_hits += sum(1 for attempt in attempts if attempt.provenance == "cache")
        if evidence.provenance == "fresh":
            fresh_obligations += 1
    return cache_hits, fresh_obligations


def _apply_baseline_if_configured(
    config: Config,
    options: VerifyOptions,
    diagnostics: tuple[Diagnostic, ...],
) -> tuple[tuple[Diagnostic, ...], tuple[Diagnostic, ...]]:
    if config.baseline is None or config.baseline == "":
        return diagnostics, ()
    baseline_path = Path(config.baseline)
    if not baseline_path.is_absolute():
        baseline_path = config.root / baseline_path
    entries = load_baseline(baseline_path)
    remaining, suppressed = apply_baseline(diagnostics, entries, _today_from(options))
    return tuple(remaining), tuple(suppressed)


def run_verify(options: VerifyOptions) -> VerifyResult:
    """Run extraction, preflight, adapter verification, rules and gating."""
    config = load_config(
        options.root,
        cli_backend=options.backend,
        cli_backends=options.backends,
        cli_cache_dir=options.cache_dir,
        cli_timeout_ms=options.timeout_ms,
        cli_options=options.options,
        cli_max_parallel=options.max_parallel,
    )
    if not options.preflight:
        config = replace(config, preflight=False)
    manifest = build_manifest(extract_project(config.root, paths=config.paths))
    if manifest.has_errors:
        message = "; ".join(f"{diagnostic.code}: {diagnostic.message}" for diagnostic in manifest.diagnostics)
        raise ExtractionError(message)
    selected_records = _select_functions(manifest, options.functions)
    selected_ids = tuple(record.item_path for record in selected_records)
    scoped_manifest = _scope_manifest(manifest, selected_records)
    contracted = [record for record in selected_records if record.has_contracts]
    preflight_needed = any(
        (
            record.target.preflight
            if record.target is not None and record.target.preflight is not None
            else config.preflight
        )
        for record in contracted
    )
    if contracted and preflight_needed != config.preflight:
        config = replace(config, preflight=preflight_needed)
    preflight = _run_preflight_if_enabled(scoped_manifest, config)
    evidences_by_id, total_spawns = _run_candidates(config, options, manifest, preflight, contracted)
    evidences = tuple(sorted(evidences_by_id.values(), key=lambda evidence: evidence.obligation_id))
    try:
        gate = evaluate_gate(evidences, require=options.require)
    except ValueError:
        if options.require != "no-counterexample":
            raise
        # The no-counterexample policy is owned by item-2333; keep the mode
        # name through the gate and report until that gate policy lands.
        gate = replace(evaluate_gate(evidences, require="proved"), require=options.require)
    rule_eval = evaluate_rules(scoped_manifest, evidences, config)
    vacuity_diagnostics = spec_strength_diagnostics(scoped_manifest)
    combined_diagnostics = tuple(
        sorted(
            [*rule_eval.diagnostics, *vacuity_diagnostics],
            key=lambda diagnostic: diagnostic.sort_key(),
        )
    )
    combined_diagnostics, baseline_suppressed = _apply_baseline_if_configured(config, options, combined_diagnostics)
    final_rules = RuleEvaluation(diagnostics=combined_diagnostics)
    cache_hits, fresh_obligations = _cache_summary(evidences)
    return VerifyResult(
        config=config,
        manifest=manifest,
        evidences=evidences,
        gate=gate,
        rules=final_rules,
        preflight=preflight,
        selected_functions=selected_ids,
        adapter_spawns=total_spawns,
        cache_hits=cache_hits,
        fresh_obligations=fresh_obligations,
        baseline_suppressed=baseline_suppressed,
    )
