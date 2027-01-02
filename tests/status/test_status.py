"""Tests for status downgrading, guarantee scopes and gate evaluation."""

from __future__ import annotations

from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from tests.conftest import write_project

from pyprove.diagnostics import Diagnostic
from pyprove.extract import extract_project
from pyprove.manifest import build_manifest
from pyprove.orchestrate import BACKEND_CONFLICT_CODE, aggregate_attempts
from pyprove.status import ALL_STATUSES, Evidence, GuaranteeScope, Status, downgrade_status, evaluate_gate, parse_status

if TYPE_CHECKING:
    from pathlib import Path

    from pyprove.models import FunctionRecord

SCOPE = GuaranteeScope(
    termination="proved",
    exceptions="none",
    integers="exact",
    floats="ieee754",
    aliasing="none",
    mutation="none",
    environment="closed",
    python_version="3.13.13",
    platform="linux",
)


def _evidence(status: Status) -> Evidence:
    return Evidence(
        obligation_id="app.f:contract",
        contract_id="app.f:contract",
        contract_ids=("app.f:requires:0",),
        contract_digest="sha256:x",
        adapter_id="mock",
        adapter_version="0.1.0",
        backend_id="mock",
        backend_version="0.2.0",
        solver_id=None,
        solver_version=None,
        translation_id="mock.v1",
        status=status,
    )


@pytest.mark.parametrize("status", list(Status))
def test_all_status_tokens_round_trip(status: Status) -> None:
    assert parse_status(status.value) is status


def test_unknown_status_token_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown status token"):
        parse_status("verified")


def test_strict_gate_accepts_only_proved_when_nonempty() -> None:
    result = evaluate_gate([_evidence(Status.PROVED)])
    assert result.passed is True
    assert result.total == 1
    assert result.counts["proved"] == 1
    for status in Status:
        if status is Status.PROVED:
            continue
        assert evaluate_gate([_evidence(status)]).passed is False


def test_zero_obligations_fails_the_strict_gate() -> None:
    result = evaluate_gate([])
    assert result.passed is False
    assert result.total == 0


def test_downgrade_rules_are_conservative() -> None:
    assert (
        downgrade_status(
            status=Status.PROVED, proof_strength="bounded", scope=SCOPE, bounds=None, assumptions=(), trusted_items=()
        ).value
        == "bounded_proved"
    )
    assert (
        downgrade_status(
            status=Status.PROVED,
            proof_strength="unbounded",
            scope=SCOPE,
            bounds={"unwind": 1},
            assumptions=(),
            trusted_items=(),
        ).value
        == "bounded_proved"
    )
    assert (
        downgrade_status(
            status=Status.PROVED,
            proof_strength="unbounded",
            scope=SCOPE,
            bounds=None,
            assumptions=("a",),
            trusted_items=(),
        ).value
        == "trusted"
    )
    assert (
        downgrade_status(
            status=Status.PROVED, proof_strength="unbounded", scope=None, bounds=None, assumptions=(), trusted_items=()
        ).value
        == "unknown"
    )
    assert (
        downgrade_status(
            status=Status.PROVED, proof_strength="none", scope=SCOPE, bounds=None, assumptions=(), trusted_items=()
        ).value
        == "unknown"
    )
    assert (
        downgrade_status(
            status=Status.FAILED, proof_strength="unbounded", scope=SCOPE, bounds=None, assumptions=(), trusted_items=()
        ).value
        == "failed"
    )


def test_scope_requires_every_field_for_completeness() -> None:
    assert SCOPE.is_complete() is True
    assert (
        GuaranteeScope(
            termination="proved",
            exceptions="none",
            integers="bounded64",
            floats="ieee754",
            aliasing="none",
            mutation="none",
            environment="closed",
            python_version="3.13",
            platform="linux",
        ).is_complete()
        is False
    )
    assert GuaranteeScope().is_complete() is False


def test_evidence_round_trips_through_dict() -> None:
    evidence = _evidence(Status.PROVED)
    assert Evidence.from_dict(evidence.to_dict()).to_dict() == evidence.to_dict()


def test_evidence_round_trips_diagnostic_details_and_witness() -> None:
    diagnostic = Diagnostic(
        code="MOCK-WITNESS",
        message="counterexample",
        path="app.py",
        line=4,
        column=5,
        function_id="app.f",
        obligation_id="app.f:contract",
        witness={"x": 0},
        details={"stage": "solver"},
    )
    evidence = Evidence(
        obligation_id="app.f:contract",
        contract_id="app.f:contract",
        contract_ids=("app.f:requires:0",),
        contract_digest="sha256:x",
        adapter_id="mock",
        adapter_version="0.1.0",
        backend_id="mock",
        backend_version="0.2.0",
        solver_id=None,
        solver_version=None,
        translation_id="mock.v1",
        status=Status.FAILED,
        diagnostics=(diagnostic,),
    )
    payload = evidence.to_dict()
    assert payload["diagnostics"][0]["witness"] == {"x": 0}
    assert payload["diagnostics"][0]["details"] == {"stage": "solver"}
    assert Evidence.from_dict(payload).to_dict() == payload


def test_evidence_old_diagnostic_payload_without_details_remains_valid() -> None:
    evidence = _evidence(Status.PROVED)
    payload = evidence.to_dict()
    assert "witness" not in payload["diagnostics"]
    round_tripped = Evidence.from_dict(payload)
    assert round_tripped.to_dict() == payload


@pytest.mark.parametrize("malformed", [{"witness": "x=0"}, {"details": [1]}, {"line": "4"}])
def test_evidence_from_dict_rejects_malformed_diagnostic(malformed: dict[str, object]) -> None:
    evidence = _evidence(Status.FAILED)
    payload = evidence.to_dict()
    payload["diagnostics"] = [{"code": "MOCK-WITNESS", "message": "counterexample", **malformed}]
    with pytest.raises(TypeError):
        Evidence.from_dict(payload)


def test_evidence_attempts_round_trip_through_dict() -> None:
    attempt = _evidence(Status.PROVED)
    aggregate = Evidence(
        obligation_id=attempt.obligation_id,
        contract_id=attempt.contract_id,
        contract_ids=attempt.contract_ids,
        contract_digest=attempt.contract_digest,
        adapter_id="multi",
        adapter_version="1",
        backend_id="multi",
        backend_version="1",
        solver_id=None,
        solver_version=None,
        translation_id="multi.v1",
        status=Status.PROVED,
        guarantee_scope=SCOPE,
        attempts=(attempt,),
    )
    round_tripped = Evidence.from_dict(aggregate.to_dict())
    assert round_tripped.to_dict() == aggregate.to_dict()
    assert len(round_tripped.attempts) == 1
    assert round_tripped.attempts[0].backend_id == "mock"


def test_no_counterexample_status_is_distinct_token() -> None:
    assert Status.NO_COUNTEREXAMPLE.value == "no_counterexample"
    assert Status.NO_COUNTEREXAMPLE in ALL_STATUSES


def _ev(status: str) -> Evidence:
    return Evidence.from_dict({"obligation_id": "o", "status": status})


def test_no_counterexample_gate_policy_is_fail_closed() -> None:
    assert evaluate_gate([_ev("proved")], require="no-counterexample").passed
    assert evaluate_gate([_ev("no_counterexample")], require="no-counterexample").passed
    for bad in (
        "failed",
        "error",
        "unknown",
        "unsupported",
        "bounded_proved",
        "trusted",
        "runtime_only",
        "uncontracted",
    ):
        assert not evaluate_gate([_ev("no_counterexample"), _ev(bad)], require="no-counterexample").passed
    assert not evaluate_gate([], require="no-counterexample").passed
    assert not evaluate_gate([_ev("no_counterexample")], require="proved").passed


def test_no_counterexample_gate_counts_all_statuses_and_tracks_unsatisfied() -> None:
    result = evaluate_gate([_ev("proved"), _ev("no_counterexample"), _ev("failed")], require="no-counterexample")
    assert result.require == "no-counterexample"
    assert result.passed is False
    assert result.total == 3
    assert result.counts["proved"] == 1
    assert result.counts["no_counterexample"] == 1
    assert result.counts["failed"] == 1
    assert [evidence.status.value for evidence in result.unsatisfied] == ["failed"]


def test_unknown_gate_require_is_rejected() -> None:
    with pytest.raises(ValueError, match="unsupported require value"):
        evaluate_gate([_ev("proved")], require="bogus")


def _record(tmp_path: Path) -> FunctionRecord:
    source = "from pyprove import pyprove, requires\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x\n"
    root = write_project(tmp_path, source)
    return build_manifest(extract_project(root)).obligations[0]


def _attempt(status: Status, backend: str) -> Evidence:
    evidence = _evidence(status)
    if status is Status.PROVED:
        evidence = replace(evidence, guarantee_scope=SCOPE)
    return replace(evidence, backend_id=backend)


def test_no_counterexample_aggregate_never_upgrades_to_proved(tmp_path: Path) -> None:
    record = _record(tmp_path)
    nc = _attempt(Status.NO_COUNTEREXAMPLE, "crosshair")
    proved = _attempt(Status.PROVED, "touchstone")
    alone = aggregate_attempts(record, (nc,))
    assert alone.status is Status.NO_COUNTEREXAMPLE
    assert alone.guarantee_scope is None
    assert not evaluate_gate((alone,), require="proved").passed
    assert evaluate_gate((alone,), require="no-counterexample").passed
    for attempts in ((nc, proved), (proved, nc)):
        mixed = aggregate_attempts(record, attempts)
        assert mixed.status is Status.PROVED
        assert not any(diagnostic.code == BACKEND_CONFLICT_CODE for diagnostic in mixed.diagnostics)


def test_no_counterexample_aggregate_failed_and_error_dominate(tmp_path: Path) -> None:
    record = _record(tmp_path)
    nc = _attempt(Status.NO_COUNTEREXAMPLE, "crosshair")
    for status in (Status.FAILED, Status.ERROR):
        bad = _attempt(status, "bad")
        aggregate = aggregate_attempts(record, (nc, bad))
        assert aggregate.status is status
        assert not any(diagnostic.code == BACKEND_CONFLICT_CODE for diagnostic in aggregate.diagnostics)
        assert not evaluate_gate((aggregate,), require="no-counterexample").passed
    conflict = aggregate_attempts(
        record,
        (_attempt(Status.PROVED, "good"), nc, _attempt(Status.FAILED, "bad")),
    )
    assert conflict.status is Status.FAILED
    assert any(diagnostic.code == BACKEND_CONFLICT_CODE for diagnostic in conflict.diagnostics)
