"""Path-scoped verification rules, overrides and diagnostics."""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import TYPE_CHECKING, Any

from pyprove.diagnostics import Diagnostic
from pyprove.status import Evidence, Status

if TYPE_CHECKING:
    from pyprove.config import Config, OverrideConfig
    from pyprove.manifest import Manifest
    from pyprove.models import FunctionRecord

_RULE_KEYS = frozenset({status.value for status in Status} | {"uncontracted", "unproved"})


def path_matches(path: str, pattern: str) -> bool:
    """Return whether a POSIX relative path matches one rule pattern."""
    normalized = PurePosixPath(path.replace("\\", "/")).as_posix()
    candidate = pattern.replace("\\", "/").strip()
    candidate = candidate.removeprefix("./")
    if candidate.endswith("/**"):
        prefix = candidate[:-3].rstrip("/")
        return normalized == prefix or normalized.startswith(prefix + "/")
    return fnmatch.fnmatchcase(normalized, candidate)


def _override_matches(path: str, override: OverrideConfig) -> bool:
    include = override.include or ("**",)
    if not any(path_matches(path, pattern) for pattern in include):
        return False
    return not any(path_matches(path, pattern) for pattern in override.exclude)


def effective_rules(config: Config, path: str) -> dict[str, str]:
    """Return the merged rule map applicable to a path."""
    rules = dict(config.rules)
    for override in config.overrides:
        if _override_matches(path, override):
            rules.update(override.rules)
    return rules


@dataclass(frozen=True, slots=True)
class RuleEvaluation:
    """Rule diagnostics and convenience error/pass accessors."""

    diagnostics: tuple[Diagnostic, ...]
    suppressed: tuple[dict[str, Any], ...] = ()

    @property
    def errors(self) -> tuple[Diagnostic, ...]:
        """Return only error-severity rule diagnostics."""
        return tuple(diagnostic for diagnostic in self.diagnostics if diagnostic.severity == "error")

    @property
    def passed(self) -> bool:
        """Return whether the rule evaluation has no errors."""
        return not self.errors


def _severity(rules: dict[str, str], key: str) -> str:
    return rules.get(key, "ignore")


def _strict_override(override: OverrideConfig) -> bool:
    return any(value == "error" for key, value in override.rules.items() if key in _RULE_KEYS)


def _uncontracted_diagnostic(function: FunctionRecord, rules: dict[str, str]) -> Diagnostic | None:
    severity = _severity(rules, "uncontracted")
    if severity == "ignore":
        return None
    return Diagnostic(
        code="PYPROVE-RULE-UNCONTRACTED",
        message=f"{function.item_path} has no pyprove contract",
        severity=severity,
        path=function.path,
        line=function.line,
        column=function.column,
        function_id=function.item_path,
    )


def _unproved_diagnostic(function: FunctionRecord, evidence: Evidence, rules: dict[str, str]) -> Diagnostic | None:
    if evidence.status is Status.PROVED:
        return None
    state = evidence.status.value
    severity = rules.get(state)
    if severity is None:
        severity = _severity(rules, "unproved")
    if severity == "ignore":
        return None
    return Diagnostic(
        code=f"PYPROVE-RULE-{state.upper()}",
        message=f"{function.item_path} is {state}, not proved",
        severity=severity,
        path=function.path,
        line=function.line,
        column=function.column,
        function_id=function.item_path,
        obligation_id=evidence.obligation_id,
    )


def _override_diagnostics(
    override: OverrideConfig,
    manifest: Manifest,
    by_obligation: dict[str, Evidence],
) -> list[Diagnostic]:
    if not _strict_override(override):
        return []
    path = override.include[0] if override.include else None
    matched_functions = [function for function in manifest.functions if _override_matches(function.path, override)]
    if not matched_functions:
        return [
            Diagnostic(
                code="PYPROVE-RULE-ZERO-SCOPE",
                message=f"strict override matched no functions: include={list(override.include)}",
                severity="error",
                path=path,
            )
        ]
    matched_contracted = [
        function for function in matched_functions if function.has_contracts and function.obligation_id in by_obligation
    ]
    if not matched_contracted:
        return [
            Diagnostic(
                code="PYPROVE-RULE-ZERO-OBLIGATIONS",
                message="strict override matched functions but no obligations",
                severity="error",
                path=path,
            )
        ]
    return []


def evaluate_rules(
    manifest: Manifest,
    evidences: tuple[Evidence, ...] | list[Evidence],
    config: Config,
) -> RuleEvaluation:
    """Evaluate uncontracted and unproved rules for one manifest."""
    diagnostics: list[Diagnostic] = []
    by_obligation = {evidence.obligation_id: evidence for evidence in evidences}

    for function in manifest.functions:
        if not function.eligible:
            continue
        rules = effective_rules(config, function.path)
        if not function.has_contracts:
            diagnostic = _uncontracted_diagnostic(function, rules)
        else:
            evidence = by_obligation.get(function.obligation_id)
            diagnostic = None if evidence is None else _unproved_diagnostic(function, evidence, rules)
        if diagnostic is not None:
            diagnostics.append(diagnostic)

    for override in config.overrides:
        diagnostics.extend(_override_diagnostics(override, manifest, by_obligation))

    known_obligations = {function.obligation_id for function in manifest.functions}
    for evidence in evidences:
        if evidence.obligation_id in known_obligations:
            continue
        diagnostics.append(
            Diagnostic(
                code=f"PYPROVE-RULE-{evidence.status.value.upper()}",
                message=f"{evidence.obligation_id} is {evidence.status.value}, not proved",
                severity="error",
                obligation_id=evidence.obligation_id,
            )
        )

    diagnostics.sort(key=lambda diagnostic: diagnostic.sort_key())
    return RuleEvaluation(diagnostics=tuple(diagnostics))
