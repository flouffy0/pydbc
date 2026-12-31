from __future__ import annotations

import fnmatch
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Any

from pyprove.config import Config, OverrideConfig
from pyprove.diagnostics import Diagnostic
from pyprove.manifest import Manifest
from pyprove.status import Evidence, Status

_RULE_KEYS = frozenset({status.value for status in Status} | {"uncontracted", "unproved"})


def path_matches(path: str, pattern: str) -> bool:
    normalized = PurePosixPath(path.replace("\\", "/")).as_posix()
    candidate = pattern.replace("\\", "/").strip()
    if candidate.startswith("./"):
        candidate = candidate[2:]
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
    rules = dict(config.rules)
    for override in config.overrides:
        if _override_matches(path, override):
            rules.update(override.rules)
    return rules


@dataclass(frozen=True, slots=True)
class RuleEvaluation:
    diagnostics: tuple[Diagnostic, ...]
    suppressed: tuple[dict[str, Any], ...] = ()

    @property
    def errors(self) -> tuple[Diagnostic, ...]:
        return tuple(diagnostic for diagnostic in self.diagnostics if diagnostic.severity == "error")

    @property
    def passed(self) -> bool:
        return not self.errors


def _severity(rules: dict[str, str], key: str) -> str:
    return rules.get(key, "ignore")


def _strict_override(override: OverrideConfig) -> bool:
    return any(value == "error" for key, value in override.rules.items() if key in _RULE_KEYS)


def evaluate_rules(
    manifest: Manifest,
    evidences: tuple[Evidence, ...] | list[Evidence],
    config: Config,
) -> RuleEvaluation:
    diagnostics: list[Diagnostic] = []
    by_obligation = {evidence.obligation_id: evidence for evidence in evidences}

    for function in manifest.functions:
        if not function.eligible:
            continue
        rules = effective_rules(config, function.path)
        if not function.has_contracts:
            severity = _severity(rules, "uncontracted")
            if severity != "ignore":
                diagnostics.append(
                    Diagnostic(
                        code="PYPROVE-RULE-UNCONTRACTED",
                        message=f"{function.item_path} has no pyprove contract",
                        severity=severity,
                        path=function.path,
                        line=function.line,
                        column=function.column,
                        function_id=function.item_path,
                    )
                )
            continue
        evidence = by_obligation.get(function.obligation_id)
        if evidence is None:
            continue
        if evidence.status is Status.PROVED:
            continue
        state = evidence.status.value
        severity = rules.get(state)
        if severity is None:
            severity = _severity(rules, "unproved")
        if severity == "ignore":
            continue
        diagnostics.append(
            Diagnostic(
                code=f"PYPROVE-RULE-{state.upper()}",
                message=f"{function.item_path} is {state}, not proved",
                severity=severity,
                path=function.path,
                line=function.line,
                column=function.column,
                function_id=function.item_path,
                obligation_id=evidence.obligation_id,
            )
        )

    for override in config.overrides:
        if not _strict_override(override):
            continue
        matched_functions = [function for function in manifest.functions if _override_matches(function.path, override)]
        if not matched_functions:
            diagnostics.append(
                Diagnostic(
                    code="PYPROVE-RULE-ZERO-SCOPE",
                    message=f"strict override matched no functions: include={list(override.include)}",
                    severity="error",
                    path=override.include[0] if override.include else None,
                )
            )
            continue
        matched_contracted = [
            function
            for function in matched_functions
            if function.has_contracts and function.obligation_id in by_obligation
        ]
        if not matched_contracted:
            diagnostics.append(
                Diagnostic(
                    code="PYPROVE-RULE-ZERO-OBLIGATIONS",
                    message="strict override matched functions but no obligations",
                    severity="error",
                    path=override.include[0] if override.include else None,
                )
            )

    for evidence in evidences:
        if evidence.obligation_id in {function.obligation_id for function in manifest.functions}:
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
