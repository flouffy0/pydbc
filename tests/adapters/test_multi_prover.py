"""Tests for ordered multi-prover orchestration, aggregation and attempts."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import TYPE_CHECKING

import pytest
from tests.conftest import MOCK_ADAPTER, run_cli, toml_value

from pyprove.config import load_config
from pyprove.errors import ConfigError
from pyprove.extract import extract_project
from pyprove.manifest import build_manifest
from pyprove.orchestrate import BACKEND_CONFLICT_CODE, aggregate_attempts
from pyprove.report import render_human, render_json, render_sarif
from pyprove.status import Evidence, GuaranteeScope, Status, evaluate_gate
from pyprove.verify import VerifyOptions, run_verify

if TYPE_CHECKING:
    from pathlib import Path

    from pyprove.models import FunctionRecord

SOURCE = (
    "from pyprove import ensures, pyprove, requires, result\n"
    "\n"
    "@pyprove\n"
    "def target(x: int) -> int:\n"
    "    requires(lambda: x >= 0)\n"
    "    ensures(lambda: result() == x)\n"
    "    return x\n"
)

PARALLEL_ADAPTER = """import argparse
import json
import sys
import time
from pathlib import Path

parser = argparse.ArgumentParser()
parser.add_argument("--id", required=True)
parser.add_argument("--peers", required=True)
parser.add_argument("--marker-dir", required=True)
args = parser.parse_args()
peers = [item for item in args.peers.split(",") if item]
marker_dir = Path(args.marker_dir)

def describe():
    return {
        "adapter": {"id": "parallel", "version": "1"},
        "backends": [{"id": args.id, "version": "1", "proof_strength": "unbounded"}],
        "capabilities": {
            "contract_features": ["requires", "ensures", "result"],
            "item_kinds": ["function"],
            "proof_strength": {"contract": "unbounded"},
            "reports_assumptions": True,
            "reports_trusted_items": True,
            "modular_callee_contracts": False,
            "translation_id": "parallel.v2",
            "supports_fresh": True,
            "v2_features": ["requires", "ensures", "result"],
        },
    }

def verify(request):
    marker_dir.mkdir(parents=True, exist_ok=True)
    (marker_dir / args.id).write_text("started", encoding="utf-8")
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if all((marker_dir / peer).exists() for peer in peers):
            break
        time.sleep(0.02)
    else:
        raise SystemExit(4)
    results = []
    for obligation in request["params"]["obligations"]:
        results.append({
            "obligation_id": obligation["obligation_id"],
            "contract_id": obligation.get("contract_id", obligation["obligation_id"]),
            "contract_ids": obligation.get("contract_ids", []),
            "contract_digest": obligation.get("contract_digest", ""),
            "status": "proved",
            "guarantee_scope": {
                "termination": "proved",
                "exceptions": "none",
                "integers": "exact",
                "floats": "none",
                "aliasing": "none",
                "mutation": "none",
                "environment": "closed",
                "python_version": "3.13.0",
                "platform": "stub",
            },
            "bounds": None,
            "assumptions": [],
            "trusted_items": [],
            "diagnostics": [],
            "translation_id": "parallel.v2",
        })
    return {"results": results}

for line in sys.stdin:
    if not line.strip():
        continue
    request = json.loads(line)
    if request["method"] == "describe":
        result = describe()
    elif request["method"] == "verify":
        result = verify(request)
    else:
        result = {"error": "unknown method"}
    frame = {"protocol": "pyprove-adapter/1", "id": request["id"], "result": result}
    print(json.dumps(frame, sort_keys=True, separators=(",", ":")))
"""

LIMITED_ADAPTER = """import json
import sys
from pathlib import Path

marker = Path(MARKER)
for line in sys.stdin:
    request = json.loads(line)
    if request["method"] == "describe":
        result = {
            "adapter": {"id": "limited", "version": "1"},
            "backends": [{"id": "limited", "version": "1", "proof_strength": "unbounded"}],
            "capabilities": {
                "contract_features": ["requires", "ensures"],
                "item_kinds": ["function"],
                "proof_strength": {"contract": "unbounded"},
                "reports_assumptions": True,
                "reports_trusted_items": True,
                "modular_callee_contracts": False,
                "translation_id": "limited.v2",
                "supports_fresh": True,
                "v2_features": ["requires", "ensures"],
            },
        }
    elif request["method"] == "verify":
        marker.write_text("called", encoding="utf-8")
        result = {"results": []}
    else:
        result = {"error": "unknown method"}
    frame = {"protocol": "pyprove-adapter/1", "id": request["id"], "result": result}
    print(json.dumps(frame, sort_keys=True, separators=(",", ":")))
"""


def _write_multi_project(  # noqa: PLR0913 - test project builder options
    root: Path,
    *,
    candidates: list[str] | None = None,
    backend_options: dict[str, dict[str, object]] | None = None,
    backend_commands: dict[str, list[str]] | None = None,
    backend_timeouts: dict[str, int] | None = None,
    max_parallel: int | None = None,
    source: str = SOURCE,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text(source, encoding="utf-8")
    options = backend_options or {}
    commands = backend_commands or {}
    timeouts = backend_timeouts or {}
    names = list(candidates or options or commands)
    if not names:
        names = ["mock"]
    chosen = candidates or names
    lines = [
        "[tool.pyprove]",
        f"backend = {toml_value(chosen)}",
        'cache_dir = ".pyprove/cache"',
        "preflight = false",
        'paths = ["."]',
    ]
    if max_parallel is not None:
        lines.append(f"max_parallel = {max_parallel}")
    lines.append("")
    configured = list(dict.fromkeys([*options, *commands, *names]))
    for name in configured:
        command = commands.get(name, ["{python}", str(MOCK_ADAPTER), "--backend", name])
        lines.extend(
            [
                f"[tool.pyprove.backends.{name}]",
                f"command = {toml_value(command)}",
                f"options = {toml_value(options.get(name, {}))}",
            ]
        )
        if name in timeouts:
            lines.append(f"timeout_ms = {timeouts[name]}")
        lines.append("")
    (root / "pyproject.toml").write_text("\n".join(lines), encoding="utf-8")
    return root


def _attempt(status: str, backend: str, *, provenance: str = "fresh") -> Evidence:
    complete_scope = GuaranteeScope(
        termination="proved",
        exceptions="none",
        integers="exact",
        floats="none",
        aliasing="none",
        mutation="none",
        environment="closed",
        python_version="3.13.0",
        platform="stub",
    )
    final_status = Status(status)
    return Evidence(
        obligation_id="app.target:contract",
        contract_id="app.target:contract",
        contract_ids=("app.target:requires:0", "app.target:ensures:0"),
        contract_digest="sha256:x",
        adapter_id=backend,
        adapter_version="1",
        backend_id=backend,
        backend_version="1",
        solver_id=None,
        solver_version=None,
        translation_id=f"{backend}.v1",
        status=final_status,
        guarantee_scope=complete_scope if final_status is Status.PROVED else None,
        assumptions=("assumption",) if final_status is Status.TRUSTED else (),
        trusted_items=("item",) if final_status is Status.TRUSTED else (),
        provenance=provenance,
        item_path="app.target",
    )


def _record(root: Path) -> FunctionRecord:
    manifest = build_manifest(extract_project(root))
    return manifest.obligations[0]


def test_multi_prover_aggregates_proved_and_records_ordered_attempts(tmp_path: Path) -> None:
    root = _write_multi_project(
        tmp_path,
        candidates=["slow", "fast"],
        backend_options={"slow": {}, "fast": {"status": "unknown"}},
    )
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    evidence = result.evidences[0]
    assert result.passed is True
    assert evidence.status is Status.PROVED
    assert evidence.backend_id == "slow"
    assert [attempt.backend_id for attempt in evidence.attempts] == ["slow", "fast"]
    assert [attempt.status for attempt in evidence.attempts] == [Status.PROVED, Status.UNKNOWN]
    assert all(attempt.attempts == () for attempt in evidence.attempts)
    assert result.adapter_spawns == 4


@pytest.mark.parametrize(
    ("peer_status", "expected"),
    [("failed", Status.FAILED), ("error", Status.ERROR)],
)
def test_multi_prover_conflicts_fail_closed(tmp_path: Path, peer_status: str, expected: Status) -> None:
    root = _write_multi_project(
        tmp_path,
        candidates=["good", "bad"],
        backend_options={"good": {}, "bad": {"status": peer_status}},
    )
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    evidence = result.evidences[0]
    assert result.passed is False
    assert evidence.status is expected
    assert any(diagnostic.code == BACKEND_CONFLICT_CODE for diagnostic in evidence.diagnostics)
    assert [(attempt.backend_id, attempt.status) for attempt in evidence.attempts] == [
        ("good", Status.PROVED),
        ("bad", expected),
    ]


def test_multi_prover_candidates_run_concurrently_when_max_parallel_allows(tmp_path: Path) -> None:
    script = tmp_path / "parallel_adapter.py"
    script.write_text(PARALLEL_ADAPTER, encoding="utf-8")
    markers = tmp_path / "markers"
    command = ["{python}", str(script), "--id", "{NAME}", "--peers", "a,b", "--marker-dir", str(markers)]
    commands = {
        "a": [item.replace("{NAME}", "a") for item in command],
        "b": [item.replace("{NAME}", "b") for item in command],
    }
    root = _write_multi_project(
        tmp_path / "project",
        candidates=["a", "b"],
        backend_commands=commands,
        max_parallel=2,
    )
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    assert result.passed is True
    assert result.evidences[0].status is Status.PROVED
    assert [attempt.backend_id for attempt in result.evidences[0].attempts] == ["a", "b"]
    assert (markers / "a").is_file()
    assert (markers / "b").is_file()


def test_capability_filtered_candidate_is_unsupported_without_blocking_proved_peer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = tmp_path / "limited-called"
    script = tmp_path / "limited_adapter.py"
    script.write_text(LIMITED_ADAPTER.replace("MARKER", repr(str(marker))), encoding="utf-8")
    root = _write_multi_project(
        tmp_path / "project",
        candidates=["limited", "full"],
        backend_commands={"limited": ["{python}", str(script)]},
        backend_options={"full": {}},
    )
    context = load_config(root, env={})
    assert context.candidate_backend_ids() == ("limited", "full")
    evidence_record = _record(root)
    assert evidence_record.required_features >= {"result"}
    monkeypatch.delenv("PYPROVE_BACKEND", raising=False)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    assert result.passed is True
    evidence = result.evidences[0]
    assert evidence.status is Status.PROVED
    assert [attempt.status for attempt in evidence.attempts] == [Status.UNSUPPORTED, Status.PROVED]
    assert any(diagnostic.code == "PYPROVE-UNSUPPORTED-CAPABILITY" for diagnostic in evidence.attempts[0].diagnostics)
    assert not marker.exists()


def test_mixed_cache_still_runs_other_candidates_and_detects_conflict(tmp_path: Path) -> None:
    root = _write_multi_project(
        tmp_path,
        candidates=["a", "b"],
        backend_options={"a": {}, "b": {"status": "failed"}},
    )
    first = run_verify(VerifyOptions(root=root, backend="a", fresh=True, all=True, preflight=False))
    assert first.passed is True
    second = run_verify(VerifyOptions(root=root, all=True, preflight=False))
    evidence = second.evidences[0]
    assert second.passed is False
    assert evidence.status is Status.FAILED
    assert [(attempt.backend_id, attempt.status, attempt.provenance) for attempt in evidence.attempts] == [
        ("a", Status.PROVED, "cache"),
        ("b", Status.FAILED, "fresh"),
    ]
    assert any(diagnostic.code == BACKEND_CONFLICT_CODE for diagnostic in evidence.diagnostics)
    assert second.adapter_spawns == 2


def test_warm_multi_prover_cache_reuses_all_candidates_without_spawns(tmp_path: Path) -> None:
    root = _write_multi_project(
        tmp_path,
        candidates=["a", "b"],
        backend_options={"a": {}, "b": {}},
    )
    first = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    assert first.passed is True
    assert first.adapter_spawns == 4
    second = run_verify(VerifyOptions(root=root, all=True, preflight=False))
    assert second.passed is True
    assert second.adapter_spawns == 0
    evidence = second.evidences[0]
    assert evidence.provenance == "cache"
    assert [attempt.provenance for attempt in evidence.attempts] == ["cache", "cache"]


def test_cli_repeated_backend_selects_ordered_candidates(tmp_path: Path) -> None:
    root = _write_multi_project(
        tmp_path,
        candidates=["a"],
        backend_options={"a": {}, "b": {}},
    )
    code, out, err = run_cli(
        "verify", str(root), "--backend", "a", "--backend", "b", "--fresh", "--all", "--format", "json"
    )
    assert code == 0, err
    payload = json.loads(out)
    obligations = payload["obligations"]
    assert len(obligations) == 1
    assert [attempt["backend"]["id"] for attempt in obligations[0]["attempts"]] == ["a", "b"]
    assert obligations[0]["status"] == "proved"


def test_attempts_appear_in_json_human_and_sarif_reports(tmp_path: Path) -> None:
    root = _write_multi_project(
        tmp_path,
        candidates=["good", "bad"],
        backend_options={"good": {}, "bad": {"status": "failed"}},
    )
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    payload = json.loads(render_json(result, view="all"))
    attempts = payload["obligations"][0]["attempts"]
    assert [attempt["backend"]["id"] for attempt in attempts] == ["good", "bad"]
    human = render_human(result, view="all")
    assert "attempts:" in human
    assert "good" in human
    assert "bad" in human
    sarif = json.loads(render_sarif(result, view="all"))
    properties = sarif["runs"][0]["results"][0]["properties"]
    assert [attempt["backend_id"] for attempt in properties["attempts"]] == ["good", "bad"]


def test_aggregate_attempts_precedence_and_conflict_rules(tmp_path: Path) -> None:
    root = _write_multi_project(tmp_path, candidates=["a"], backend_options={"a": {}})
    record = _record(root)
    trusted = aggregate_attempts(record, (_attempt("unknown", "a"), _attempt("trusted", "b")))
    assert trusted.status is Status.TRUSTED
    bounded = aggregate_attempts(record, (_attempt("bounded_proved", "a"), _attempt("trusted", "b")))
    assert bounded.status is Status.TRUSTED
    unknown = aggregate_attempts(record, (_attempt("unsupported", "a"), _attempt("unknown", "b")))
    assert unknown.status is Status.UNKNOWN
    conflict = aggregate_attempts(record, (_attempt("proved", "a"), _attempt("failed", "b")))
    assert conflict.status is Status.FAILED
    assert any(diagnostic.code == BACKEND_CONFLICT_CODE for diagnostic in conflict.diagnostics)
    error_conflict = aggregate_attempts(record, (_attempt("proved", "a"), _attempt("error", "b")))
    assert error_conflict.status is Status.ERROR
    cache = aggregate_attempts(
        record, (_attempt("proved", "a", provenance="cache"), _attempt("proved", "b", provenance="cache"))
    )
    assert cache.provenance == "cache"
    mixed = aggregate_attempts(record, (_attempt("proved", "a", provenance="cache"), _attempt("unknown", "b")))
    assert mixed.provenance == "fresh"


def test_incomplete_or_partial_combinations_never_satisfy_strict_gate(tmp_path: Path) -> None:
    root = _write_multi_project(tmp_path, candidates=["a"], backend_options={"a": {}})
    record = _record(root)
    bounded_trusted = aggregate_attempts(record, (_attempt("bounded_proved", "a"), _attempt("trusted", "b")))
    assert bounded_trusted.status is Status.TRUSTED
    unknown_unsupported = aggregate_attempts(record, (_attempt("unknown", "a"), _attempt("unsupported", "b")))
    assert unknown_unsupported.status is Status.UNKNOWN
    malformed = replace(_attempt("proved", "a"), bounds={"unwind": 2})
    incomplete_proved = aggregate_attempts(record, (malformed,))
    assert incomplete_proved.status is Status.UNKNOWN
    for aggregate in (bounded_trusted, unknown_unsupported, incomplete_proved):
        gate = evaluate_gate((aggregate,), require="proved")
        assert gate.passed is False


def test_unknown_candidate_fails_closed_with_config_error(tmp_path: Path) -> None:
    source = SOURCE.replace("@pyprove\n", '@pyprove(backends=("missing",))\n')
    root = _write_multi_project(tmp_path, candidates=["a"], backend_options={"a": {}}, source=source)
    with pytest.raises(ConfigError) as exc:
        run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    assert exc.value.code == "PYPROVE-CONFIG-003"


def test_target_backends_override_config_candidates(tmp_path: Path) -> None:
    source = SOURCE.replace("@pyprove\n", '@pyprove(backends=("secondary",))\n')
    root = _write_multi_project(
        tmp_path,
        candidates=["primary", "secondary"],
        backend_options={"primary": {}, "secondary": {"status": "unknown"}},
        source=source,
    )
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    evidence = result.evidences[0]
    assert result.passed is False
    assert evidence.status is Status.UNKNOWN
    assert evidence.backend_id == "secondary"
    assert [(attempt.backend_id, attempt.status) for attempt in evidence.attempts] == [("secondary", Status.UNKNOWN)]


def test_multi_prover_per_candidate_timeout_is_an_error_attempt(tmp_path: Path) -> None:
    slow_command = ["{python}", str(MOCK_ADAPTER), "--backend", "slow", "--sleep", "2"]
    root = _write_multi_project(
        tmp_path / "project",
        candidates=["good", "slow"],
        backend_options={"good": {}, "slow": {}},
        backend_commands={"slow": slow_command},
        backend_timeouts={"good": 5000, "slow": 50},
    )
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    evidence = result.evidences[0]
    assert result.passed is False
    assert evidence.status is Status.ERROR
    assert [(attempt.backend_id, attempt.status) for attempt in evidence.attempts] == [
        ("good", Status.PROVED),
        ("slow", Status.ERROR),
    ]
    assert any(diagnostic.code == BACKEND_CONFLICT_CODE for diagnostic in evidence.diagnostics)


def test_multi_prover_insufficient_attempts_are_not_reused_from_cache(tmp_path: Path) -> None:
    root = _write_multi_project(
        tmp_path,
        candidates=["a", "b"],
        backend_options={"a": {"status": "unknown"}, "b": {"status": "unknown"}},
    )
    first = run_verify(VerifyOptions(root=root, fresh=True, all=True, preflight=False))
    assert first.adapter_spawns == 4
    assert first.evidences[0].status is Status.UNKNOWN
    second = run_verify(VerifyOptions(root=root, all=True, preflight=False))
    evidence = second.evidences[0]
    assert second.adapter_spawns == 2
    assert evidence.status is Status.UNKNOWN
    assert evidence.provenance == "fresh"
    assert [attempt.provenance for attempt in evidence.attempts] == ["fresh", "fresh"]
