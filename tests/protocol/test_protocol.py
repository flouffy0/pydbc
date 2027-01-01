"""Tests for adapter protocol parsing and errors."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from tests.conftest import MOCK_ADAPTER

from pyprove.errors import ProtocolError
from pyprove.extract import extract_project
from pyprove.manifest import build_manifest
from pyprove.protocol import (
    AdapterDescriptor,
    build_verify_request,
    describe_adapter,
    expand_command,
    parse_verify_result,
    run_adapter_requests,
)

if TYPE_CHECKING:
    from pathlib import Path

    from pyprove.manifest import Manifest
    from pyprove.models import FunctionRecord

COMMAND = ("{python}", str(MOCK_ADAPTER))


def _record(tmp_path: Path, source: str) -> tuple[Manifest, FunctionRecord]:
    (tmp_path / "app.py").write_text(source, encoding="utf-8")
    manifest = build_manifest(extract_project(tmp_path))
    return manifest, manifest.obligations[0]


def _raw_result(record: FunctionRecord, status: str = "proved", **overrides: object) -> dict[str, object]:
    result: dict[str, object] = {
        "obligation_id": record.obligation_id,
        "contract_id": record.obligation_id,
        "contract_ids": list(record.contract_ids()),
        "contract_digest": record.bundle_digest,
        "status": status,
        "guarantee_scope": None,
        "bounds": None,
        "assumptions": [],
        "trusted_items": [],
        "diagnostics": [],
        "translation_id": "mock.v1",
    }
    result.update(overrides)
    return result


def test_describe_reports_mock_capabilities(tmp_path: Path) -> None:
    descriptor = describe_adapter(COMMAND, tmp_path, timeout_ms=5000)
    assert isinstance(descriptor, AdapterDescriptor)
    assert descriptor.adapter_id == "mock"
    assert descriptor.backend("mock").proof_strength == "unbounded"
    assert descriptor.capability("modular_callee_contracts") is False
    round_tripped = AdapterDescriptor.from_dict(descriptor.to_dict())
    assert round_tripped == descriptor


def test_describe_declares_modular_capability_when_requested(tmp_path: Path) -> None:
    descriptor = describe_adapter((*COMMAND, "--modular"), tmp_path, timeout_ms=5000)
    assert descriptor.capability("modular_callee_contracts") is True


def test_describe_rejects_missing_capabilities(tmp_path: Path) -> None:
    script = tmp_path / "adapter.py"
    script.write_text(
        "import json, sys\n"
        "for line in sys.stdin:\n"
        "    request = json.loads(line)\n"
        "    print(json.dumps({'protocol':'pyprove-adapter/1','id':request['id'],'result':{'adapter':{'id':'x','version':'1'},'backends':[{'id':'x','version':'1','proof_strength':'unbounded'}],'capabilities':{}}}))\n",
        encoding="utf-8",
    )
    with pytest.raises(ProtocolError):
        describe_adapter(("python", str(script)), tmp_path, timeout_ms=5000)


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("malformed", "PYPROVE-PROTOCOL-FRAME"),
        ("wrong_id", "PYPROVE-PROTOCOL-MISSING"),
        ("crash", "PYPROVE-PROTOCOL-EXIT"),
    ],
)
def test_protocol_faults_are_errors(tmp_path: Path, fault: str, code: str) -> None:
    command = (*COMMAND, "--fault", fault)
    with pytest.raises(ProtocolError) as exc:
        describe_adapter(command, tmp_path, timeout_ms=5000)
    assert exc.value.code == code


def test_protocol_timeout_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(ProtocolError) as exc:
        describe_adapter((*COMMAND, "--sleep", "1"), tmp_path, timeout_ms=100)
    assert exc.value.code == "PYPROVE-PROTOCOL-TIMEOUT"


def test_parse_verify_result_downgrades_bound_and_trusted_evidence(tmp_path: Path) -> None:
    source = "from pyprove import pyprove, requires\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x\n"
    _, record = _record(tmp_path, source)
    descriptor = describe_adapter(COMMAND, tmp_path, timeout_ms=5000)
    scope = {
        "termination": "proved",
        "exceptions": "none",
        "integers": "exact",
        "floats": "ieee754",
        "aliasing": "none",
        "mutation": "none",
        "environment": "closed",
        "python_version": "3.13.13",
        "platform": "linux",
    }
    bounded = parse_verify_result(
        {"results": [_raw_result(record, guarantee_scope=scope, bounds={"unwind": 4})]},
        [record],
        descriptor,
        "mock",
        {},
    )
    assert bounded[0].status.value == "bounded_proved"
    trusted = parse_verify_result(
        {"results": [_raw_result(record, guarantee_scope=scope, assumptions=["a"])]},
        [record],
        descriptor,
        "mock",
        {},
    )
    assert trusted[0].status.value == "trusted"
    incomplete = parse_verify_result(
        {"results": [_raw_result(record, guarantee_scope={**scope, "termination": "unknown"})]},
        [record],
        descriptor,
        "mock",
        {},
    )
    assert incomplete[0].status.value == "unknown"


def test_parse_verify_result_rejects_mismatched_digest_and_ids(tmp_path: Path) -> None:
    source = "from pyprove import pyprove, requires\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x\n"
    _, record = _record(tmp_path, source)
    descriptor = describe_adapter(COMMAND, tmp_path, timeout_ms=5000)
    with pytest.raises(ProtocolError) as digest_error:
        parse_verify_result(
            {"results": [_raw_result(record, contract_digest="sha256:bad")]}, [record], descriptor, "mock", {}
        )
    assert digest_error.value.code == "PYPROVE-PROTOCOL-DIGEST"
    with pytest.raises(ProtocolError):
        parse_verify_result({"results": []}, [record], descriptor, "mock", {})
    with pytest.raises(ProtocolError):
        parse_verify_result(
            {"results": [_raw_result(record, contract_ids=["app.f:requires:9"])]},
            [record],
            descriptor,
            "mock",
            {},
        )


def test_verify_request_and_batch_response_round_trip(tmp_path: Path) -> None:
    source = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= 0)\n    return x\n"
    manifest, record = _record(tmp_path, source)
    descriptor = describe_adapter(COMMAND, tmp_path, timeout_ms=5000)
    request = build_verify_request([record], root=tmp_path, options={}, fresh=True, run_dir=tmp_path / "run")
    responses = run_adapter_requests(COMMAND, tmp_path, [request], timeout_ms=5000)
    evidences = parse_verify_result(responses[0], [record], descriptor, "mock", {})
    assert evidences[0].status.value == "proved"
    assert evidences[0].contract_digest == record.bundle_digest
    assert manifest.obligations[0].contract_ids() == record.contract_ids()


def test_parse_verify_result_enriches_locations_and_preserves_details(tmp_path: Path) -> None:
    source = "from pyprove import pyprove, requires\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x\n"
    _, record = _record(tmp_path, source)
    descriptor = describe_adapter(COMMAND, tmp_path, timeout_ms=5000)
    evidence = parse_verify_result(
        {
            "results": [
                _raw_result(
                    record,
                    status="failed",
                    diagnostics=[
                        {
                            "code": "MOCK-WITNESS",
                            "message": "counterexample",
                            "witness": {"x": -1},
                            "details": {"stage": "solver", "obligation": "positive"},
                        }
                    ],
                )
            ]
        },
        [record],
        descriptor,
        "mock",
        {},
    )[0]
    diagnostic = evidence.diagnostics[0]
    assert diagnostic.path == record.path
    assert diagnostic.line == record.line
    assert diagnostic.column == record.column
    assert diagnostic.function_id == record.item_path
    assert diagnostic.obligation_id == record.obligation_id
    assert diagnostic.witness == {"x": -1}
    assert diagnostic.details == {"stage": "solver", "obligation": "positive"}
    round_tripped = type(evidence).from_dict(evidence.to_dict())
    assert round_tripped.to_dict() == evidence.to_dict()


def test_parse_verify_result_keeps_explicit_diagnostic_location(tmp_path: Path) -> None:
    source = "from pyprove import pyprove, requires\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x\n"
    _, record = _record(tmp_path, source)
    descriptor = describe_adapter(COMMAND, tmp_path, timeout_ms=5000)
    evidence = parse_verify_result(
        {
            "results": [
                _raw_result(
                    record,
                    status="failed",
                    diagnostics=[
                        {
                            "code": "MOCK-WITNESS",
                            "message": "counterexample",
                            "path": "other.py",
                            "line": 99,
                            "column": 7,
                            "function_id": "app.other",
                        }
                    ],
                )
            ]
        },
        [record],
        descriptor,
        "mock",
        {},
    )[0]
    diagnostic = evidence.diagnostics[0]
    assert (diagnostic.path, diagnostic.line, diagnostic.column, diagnostic.function_id) == (
        "other.py",
        99,
        7,
        "app.other",
    )
    assert diagnostic.obligation_id == record.obligation_id


@pytest.mark.parametrize(
    "malformed",
    [
        {"witness": "x=0"},
        {"details": [1, 2]},
        {"path": 12},
        {"line": "4"},
        {"column": True},
        {"function_id": []},
        {"obligation_id": "app.other:contract"},
    ],
)
def test_parse_verify_result_rejects_malformed_diagnostic_fields(tmp_path: Path, malformed: dict[str, object]) -> None:
    source = "from pyprove import pyprove, requires\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x\n"
    _, record = _record(tmp_path, source)
    descriptor = describe_adapter(COMMAND, tmp_path, timeout_ms=5000)
    diagnostic = {"code": "MOCK-WITNESS", "message": "counterexample", **malformed}
    with pytest.raises(ProtocolError) as exc:
        parse_verify_result(
            {"results": [_raw_result(record, status="failed", diagnostics=[diagnostic])]},
            [record],
            descriptor,
            "mock",
            {},
        )
    assert exc.value.code == "PYPROVE-PROTOCOL-DIAGNOSTIC"


def test_expand_command_substitutes_python_and_root(tmp_path: Path) -> None:
    expanded = expand_command(("{python}", "{root}/adapter.py"), tmp_path)
    assert expanded[0].endswith("python") or "python" in expanded[0]
    assert expanded[1] == f"{tmp_path}/adapter.py"


def test_describe_rejects_missing_v2_features(tmp_path: Path) -> None:
    script = tmp_path / "adapter.py"
    descriptor = {
        "adapter": {"id": "x", "version": "1"},
        "backends": [{"id": "x", "version": "1", "proof_strength": "unbounded"}],
        "capabilities": {
            "contract_features": ["requires"],
            "item_kinds": ["function"],
            "proof_strength": {"contract": "unbounded"},
            "reports_assumptions": True,
            "reports_trusted_items": True,
            "modular_callee_contracts": False,
            "translation_id": "x.v1",
            "supports_fresh": True,
        },
    }
    script.write_text(
        "import json, sys\n"
        f"descriptor = {descriptor!r}\n"
        "for line in sys.stdin:\n"
        "    request = json.loads(line)\n"
        "    frame = {'protocol': 'pyprove-adapter/1', 'id': request['id'], 'result': descriptor}\n"
        "    print(json.dumps(frame))\n",
        encoding="utf-8",
    )
    with pytest.raises(ProtocolError, match="v2_features"):
        describe_adapter(("python", str(script)), tmp_path, timeout_ms=5000)
