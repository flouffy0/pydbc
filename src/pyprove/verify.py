from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from typing import Any

from pyprove.cache import CacheStore
from pyprove.config import Config, load_config
from pyprove.diagnostics import Diagnostic
from pyprove.errors import ConfigError, ExtractionError, PreflightError, ProtocolError, PyproveError
from pyprove.extract import extract_project
from pyprove.key import adapter_fingerprint, build_cache_key
from pyprove.manifest import Manifest, build_manifest
from pyprove.models import FunctionRecord
from pyprove.policy import apply_baseline, load_baseline
from pyprove.preflight import PreflightResult, run_preflight
from pyprove.protocol import (
    AdapterDescriptor,
    build_verify_request,
    describe_adapter,
    parse_verify_result,
    run_adapter_requests,
)
from pyprove.report import build_report_dict, render_human, render_json, render_sarif
from pyprove.rules import RuleEvaluation, evaluate_rules
from pyprove.status import Evidence, GateResult, Status, evaluate_gate
from pyprove.vacuity import spec_strength_diagnostics


@dataclass(frozen=True, slots=True)
class VerifyOptions:
    root: Path = Path(".")
    backend: str | None = None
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


@dataclass(slots=True)
class VerifyResult:
    config: Config
    manifest: Manifest
    evidences: tuple[Evidence, ...]
    gate: GateResult
    rules: RuleEvaluation
    preflight: PreflightResult | None
    selected_functions: tuple[str, ...]
    adapter_spawns: int = 0
    baseline_suppressed: tuple[Diagnostic, ...] = ()

    @property
    def passed(self) -> bool:
        return self.gate.passed and self.rules.passed and (self.preflight is None or self.preflight.ok)

    @property
    def exit_code(self) -> int:
        return 0 if self.passed else 1

    def report_dict(self, *, view: str | None = None) -> dict[str, Any]:
        return build_report_dict(
            self, view=view or ("all" if self.gate.total and not self.gate.unsatisfied else "unsatisfied")
        )

    def render(self, fmt: str, *, view: str = "unsatisfied") -> str:
        if fmt == "json":
            return render_json(self, view=view)
        if fmt == "sarif":
            return render_sarif(self, view=view)
        if fmt == "human":
            return render_human(self, view=view)
        raise ConfigError(f"unknown output format {fmt!r}", code="PYPROVE-CONFIG-007")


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
        diagnostics=(Diagnostic(code="PYPROVE-PROTOCOL-ERROR", message=message, obligation_id=record.obligation_id),),
        provenance="fresh",
        item_path=record.item_path,
    )


def _unsupported_evidence(
    record: FunctionRecord, descriptor: AdapterDescriptor, backend_id: str, options: dict[str, Any]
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
                code="PYPROVE-UNSUPPORTED",
                message=record.unsupported_reason or "outside the v0 supported subset",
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
    if raw:
        try:
            return date.fromisoformat(raw)
        except ValueError as exc:
            raise ConfigError("PYPROVE_TODAY must be YYYY-MM-DD", code="PYPROVE-CONFIG-008") from exc
    return date.today()


def _select_functions(manifest: Manifest, filters: tuple[str, ...]) -> tuple[FunctionRecord, ...]:
    if not filters:
        return manifest.functions
    known = {record.item_path for record in manifest.functions}
    unknown = sorted(item for item in filters if item not in known)
    if unknown:
        available = (
            ", ".join(sorted(record.item_path for record in manifest.functions if record.has_contracts)) or "(none)"
        )
        raise ConfigError(
            f"unknown function(s): {', '.join(unknown)}; available contracted functions: {available}",
            code="PYPROVE-CONFIG-009",
        )
    selected = set(filters)
    return tuple(record for record in manifest.functions if record.item_path in selected)


def run_verify(options: VerifyOptions) -> VerifyResult:
    config = load_config(
        options.root,
        cli_backend=options.backend,
        cli_cache_dir=options.cache_dir,
        cli_timeout_ms=options.timeout_ms,
        cli_options=options.options,
    )
    if not options.preflight:
        config = replace(config, preflight=False)
    extraction = extract_project(config.root, paths=config.paths)
    manifest = build_manifest(extraction)
    if manifest.has_errors:
        message = "; ".join(f"{diagnostic.code}: {diagnostic.message}" for diagnostic in manifest.diagnostics)
        raise ExtractionError(message)
    selected_records = _select_functions(manifest, options.functions)
    selected_ids = tuple(record.item_path for record in selected_records)
    scoped_manifest = Manifest(
        schema=manifest.schema,
        canonical_version=manifest.canonical_version,
        functions=selected_records,
        diagnostics=manifest.diagnostics,
        files=manifest.files,
        closure_digest=manifest.closure_digest,
        declarations_digest=manifest.declarations_digest,
        static_closed=manifest.static_closed,
    )
    preflight: PreflightResult | None = None
    if config.preflight:
        preflight = run_preflight(scoped_manifest, config)
        if not preflight.ok:
            message = "; ".join(f"{diagnostic.code}: {diagnostic.message}" for diagnostic in preflight.diagnostics)
            raise PreflightError(message or "ty/ruff preflight failed")
    backend_id = config.backend_config(options.backend).id
    backend_config = config.backend_config(backend_id)
    effective_options = config.effective_options(backend_id, options.options)
    timeout_ms = config.effective_timeout(backend_id, options.timeout_ms)
    cache = CacheStore(config.cache_dir)
    cache_reads = not options.no_cache and not options.fresh
    cache_writes = not options.no_cache
    fingerprint = adapter_fingerprint(backend_config.command, config.root)
    descriptor: AdapterDescriptor | None = None
    descriptor_error: str | None = None
    adapter_spawns = 0
    if cache_reads:
        cached_descriptor = cache.read_descriptor(fingerprint)
        if cached_descriptor is not None:
            try:
                descriptor = AdapterDescriptor.from_dict(cached_descriptor)
            except ProtocolError:
                descriptor = None
    if descriptor is None:
        try:
            descriptor = describe_adapter(backend_config.command, config.root, timeout_ms=timeout_ms)
            adapter_spawns += 1
            if cache_writes:
                cache.write_descriptor(fingerprint, descriptor.to_dict())
        except PyproveError as exc:
            descriptor_error = str(exc)
    supported = [record for record in selected_records if record.has_contracts and record.supported]
    unsupported = [record for record in selected_records if record.has_contracts and not record.supported]
    all_obligations = [record for record in selected_records if record.has_contracts]
    evidences_by_id: dict[str, Evidence] = {}
    if descriptor_error is not None or descriptor is None:
        message = descriptor_error or "adapter describe failed"
        for record in all_obligations:
            evidences_by_id[record.obligation_id] = _error_evidence(record, message, descriptor, backend_id)
    else:
        for record in unsupported:
            evidences_by_id[record.obligation_id] = _unsupported_evidence(
                record, descriptor, backend_id, effective_options
            )
        ty_version = preflight.version if preflight is not None else "disabled"
        modular_capability = bool(descriptor.capability("modular_callee_contracts"))
        keys: dict[str, str] = {}
        misses: list[FunctionRecord] = []
        for record in supported:
            key = build_cache_key(
                record,
                manifest,
                descriptor,
                backend_id,
                effective_options,
                modular=modular_capability,
                static_closed=manifest.static_closed,
                adapter_digest=fingerprint,
                ty_version=ty_version,
            )
            keys[record.obligation_id] = key
            hit: Evidence | None = None
            if cache_reads:
                cached = cache.read_entry(key)
                if (
                    cached is not None
                    and cached.obligation_id == record.obligation_id
                    and cached.contract_digest == record.bundle_digest
                    and cached.status is Status.PROVED
                    and cached.guarantee_scope is not None
                    and cached.guarantee_scope.is_complete()
                    and not cached.assumptions
                    and not cached.trusted_items
                ):
                    hit = replace(cached, provenance="cache")
            if hit is not None:
                evidences_by_id[record.obligation_id] = hit
            else:
                misses.append(record)
        if misses:
            request = build_verify_request(
                misses,
                root=config.root,
                options=effective_options,
                fresh=options.fresh,
                run_dir=config.cache_dir / "run",
            )
            try:
                adapter_spawns += 1
                raw_results = run_adapter_requests(
                    backend_config.command,
                    config.root,
                    [request],
                    timeout_ms=timeout_ms,
                )
                fresh_evidences = parse_verify_result(
                    raw_results[0],
                    misses,
                    descriptor,
                    backend_id,
                    effective_options,
                )
            except PyproveError as exc:
                for record in misses:
                    evidences_by_id[record.obligation_id] = _error_evidence(record, str(exc), descriptor, backend_id)
            else:
                for evidence in fresh_evidences:
                    evidences_by_id[evidence.obligation_id] = evidence
                    if cache_writes and evidence.status is not Status.ERROR:
                        cache.write_entry(keys[evidence.obligation_id], evidence)
    evidences = tuple(sorted(evidences_by_id.values(), key=lambda evidence: evidence.obligation_id))
    gate = evaluate_gate(evidences, require=options.require)
    rule_eval = evaluate_rules(scoped_manifest, evidences, config)
    vacuity_diagnostics = spec_strength_diagnostics(scoped_manifest)
    combined_diagnostics = tuple(
        sorted(
            [*rule_eval.diagnostics, *vacuity_diagnostics],
            key=lambda diagnostic: diagnostic.sort_key(),
        )
    )
    baseline_suppressed: tuple[Diagnostic, ...] = ()
    if config.baseline:
        baseline_path = Path(config.baseline)
        if not baseline_path.is_absolute():
            baseline_path = config.root / baseline_path
        entries = load_baseline(baseline_path)
        remaining, suppressed = apply_baseline(combined_diagnostics, entries, _today_from(options))
        combined_diagnostics = tuple(remaining)
        baseline_suppressed = tuple(suppressed)
    final_rules = RuleEvaluation(diagnostics=combined_diagnostics)
    return VerifyResult(
        config=config,
        manifest=manifest,
        evidences=evidences,
        gate=gate,
        rules=final_rules,
        preflight=preflight,
        selected_functions=selected_ids,
        adapter_spawns=adapter_spawns,
        baseline_suppressed=baseline_suppressed,
    )
