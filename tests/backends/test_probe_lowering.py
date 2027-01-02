"""Probe-confirmed adapter gaps are either lowered with corpus evidence or documented."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
PROBE_PATH = REPO_ROOT / "artifacts" / "backend-probes" / "typed-kernels.json"
CORPUS_PATH = REPO_ROOT / "tests" / "fixtures" / "backends" / "corpus" / "corpus.json"
GATE_STAGES = frozenset({"adapter_precheck", "core_gate"})


def _load_probe_and_corpus() -> tuple[dict[str, Any], dict[str, Any]]:
    probe: dict[str, Any] = json.loads(PROBE_PATH.read_text(encoding="utf-8"))
    corpus: dict[str, Any] = json.loads(CORPUS_PATH.read_text(encoding="utf-8"))
    return probe, corpus


def _typed_corpus_cases(corpus: dict[str, Any]) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = [item for item in corpus["cases"] if item.get("family") == "typed_kernel"]
    return cases


def _matching_cases(item: dict[str, Any], typed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    function = str(item["function"]).removeprefix("app.")
    return [
        case
        for case in typed
        if case.get("kind") == item.get("kind") and (item["id"] in case["id"] or case["function"] == function)
    ]


def test_gate_blocked_raw_provable_probe_cases_have_proved_corpus_evidence() -> None:
    probe, corpus = _load_probe_and_corpus()
    typed = _typed_corpus_cases(corpus)
    blocked = [
        item for item in probe["cases"] if item.get("raw_backend_provable") and item.get("blocker_stage") in GATE_STAGES
    ]
    for item in blocked:
        matching = _matching_cases(item, typed)
        assert matching, f"missing corpus evidence for {item['id']}"
        if item.get("kind") == "negative":
            for case in matching:
                assert item["backend"] in case.get("forbid_proved", [])
                assert "proved" not in case.get("expected", {}).get(item["backend"], [])
        else:
            assert any("proved" in case.get("expected", {}).get(item["backend"], []) for case in matching)
    # Audit item-2354: the probe artifact has zero raw-backend-provable
    # observations blocked at adapter_precheck or core_gate.
    assert blocked == [], (
        "probe artifact now has raw-backend-provable gate-blocked candidates; "
        "implement minimal lowerings and add positive/negative corpus evidence"
    )


def test_gate_blocked_non_provable_probe_cases_are_documented_unsupported() -> None:
    probe, corpus = _load_probe_and_corpus()
    typed = _typed_corpus_cases(corpus)
    documented = [
        item
        for item in probe["cases"]
        if item.get("blocker_stage") in GATE_STAGES and not item.get("raw_backend_provable")
    ]
    assert documented, "expected gate-blocked observations that stay unsupported"
    for item in documented:
        assert item.get("status") == "unsupported", (item["id"], item["backend"])
        for case in _matching_cases(item, typed):
            expected = case.get("expected", {}).get(item["backend"], [])
            assert expected == ["unsupported"], (item["id"], item["backend"], expected)
            assert item["backend"] in case.get("forbid_proved", []), (
                item["id"],
                item["backend"],
            )
