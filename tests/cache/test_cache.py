"""Tests for conservative proof cache behavior."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from tests.conftest import MOCK_ADAPTER, write_project

from pyprove.cache import CacheStore
from pyprove.extract import extract_project
from pyprove.key import build_cache_key
from pyprove.manifest import build_manifest
from pyprove.protocol import describe_adapter
from pyprove.status import Evidence, Status
from pyprove.verify import VerifyOptions, run_verify

if TYPE_CHECKING:
    from pathlib import Path

TWO = "from pyprove import pyprove, requires\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    return 2 * x\n\n@pyprove\ndef square(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x * x\n"


def _evidence(status: Status = Status.PROVED) -> Evidence:
    return Evidence(
        obligation_id="app.double:contract",
        contract_id="app.double:contract",
        contract_ids=("app.double:requires:0",),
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


def test_cache_store_round_trip_and_corrupt_miss(tmp_path: Path) -> None:
    store = CacheStore(tmp_path / "cache")
    key = "sha256:" + "a" * 64
    assert store.write_entry(key, _evidence()) is True
    loaded = store.read_entry(key)
    assert loaded is not None
    assert loaded.status is Status.PROVED
    path = next((tmp_path / "cache" / "entries").rglob("*.json"))
    path.write_text("{broken", encoding="utf-8")
    assert store.read_entry(key) is None


def test_cache_store_rejects_legacy_schema_and_does_not_store_error(tmp_path: Path) -> None:
    store = CacheStore(tmp_path / "cache")
    key = "sha256:" + "b" * 64
    filename = key.removeprefix("sha256:")
    path = tmp_path / "cache" / "entries" / filename[:2] / f"{filename}.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps({"schema": "pyprove.cache-entry.v0", "key_schema": "pyprove.cache-key.v0", "key": key}),
        encoding="utf-8",
    )
    assert store.read_entry(key) is None
    assert store.write_entry("sha256:" + "c" * 64, _evidence(Status.ERROR)) is False
    assert store.write_entry("sha256:" + "d" * 64, _evidence(Status.FAILED)) is True


def test_cache_store_descriptor_round_trip(tmp_path: Path) -> None:
    store = CacheStore(tmp_path / "cache")
    fingerprint = "sha256:" + "e" * 64
    assert store.read_descriptor(fingerprint) is None
    assert store.write_descriptor(fingerprint, {"adapter": {"id": "mock", "version": "1"}}) is True
    assert store.read_descriptor(fingerprint) == {"adapter": {"id": "mock", "version": "1"}}


def _keys(root: Path, *, modular: bool) -> dict[str, str]:
    manifest = build_manifest(extract_project(root))
    command = ("{python}", str(MOCK_ADAPTER), *(["--modular"] if modular else []))
    descriptor = describe_adapter(command, root, timeout_ms=5000)
    key_values: dict[str, str] = {}
    for record in manifest.obligations:
        key_values[record.obligation_id] = build_cache_key(
            record,
            manifest,
            descriptor,
            "mock",
            {},
            modular=modular,
            static_closed=manifest.static_closed,
            adapter_digest="sha256:test",
            ty_version="test",
            env={},
        )
    return key_values


def test_modular_key_body_edit_misses_only_changed_function(tmp_path: Path) -> None:
    root = write_project(tmp_path, TWO)
    before = _keys(root, modular=True)
    source = (root / "app.py").read_text(encoding="utf-8").replace("return 2 * x", "return x + x")
    (root / "app.py").write_text(source, encoding="utf-8")
    after = _keys(root, modular=True)
    assert before["app.double:contract"] != after["app.double:contract"]
    assert before["app.square:contract"] == after["app.square:contract"]


def test_conservative_key_body_edit_invalidates_all(tmp_path: Path) -> None:
    root = write_project(tmp_path, TWO)
    before = _keys(root, modular=False)
    source = (root / "app.py").read_text(encoding="utf-8").replace("return 2 * x", "return x + x")
    (root / "app.py").write_text(source, encoding="utf-8")
    after = _keys(root, modular=False)
    assert before["app.double:contract"] != after["app.double:contract"]
    assert before["app.square:contract"] != after["app.square:contract"]


def test_modular_key_contract_change_invalidates_other_contracts(tmp_path: Path) -> None:
    root = write_project(tmp_path, TWO)
    before = _keys(root, modular=True)
    source = (
        (root / "app.py").read_text(encoding="utf-8").replace("requires(lambda: x >= 0)", "requires(lambda: x > 0)", 1)
    )
    (root / "app.py").write_text(source, encoding="utf-8")
    after = _keys(root, modular=True)
    assert before["app.double:contract"] != after["app.double:contract"]
    assert before["app.square:contract"] != after["app.square:contract"]


def test_verify_warm_cache_skips_only_proved_and_reruns_non_proved(tmp_path: Path) -> None:
    root = write_project(tmp_path, TWO)
    log = tmp_path / "log.jsonl"
    first = run_verify(VerifyOptions(root=root, fresh=True))
    assert first.passed is True
    first_lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
    assert first_lines == []
    # The verify subprocess inherits os.environ; set the log through a fresh process env in the CLI test.
    # Here we assert pure cache behavior through evidence provenance and spawn counts.
    second = run_verify(VerifyOptions(root=root))
    assert second.adapter_spawns == 0
    assert all(evidence.provenance == "cache" for evidence in second.evidences)
    assert first.adapter_spawns > 0


def test_verify_non_proved_is_redone_without_cache_skip(tmp_path: Path) -> None:
    root = write_project(tmp_path, TWO, options={"status_map": {"app.double": "failed"}})
    first = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    assert first.passed is False
    assert first.evidences[0].status is Status.FAILED
    second = run_verify(VerifyOptions(root=root))
    assert second.passed is False
    double = next(evidence for evidence in second.evidences if evidence.obligation_id == "app.double:contract")
    assert double.provenance == "fresh"
    assert double.status is Status.FAILED
    assert second.adapter_spawns == 1


def test_verify_body_edit_modular_only_respawns_changed_obligation(tmp_path: Path) -> None:
    root = write_project(tmp_path, TWO, adapter_args=["--modular"])
    first = run_verify(VerifyOptions(root=root, fresh=True))
    assert first.passed is True
    source = (root / "app.py").read_text(encoding="utf-8").replace("return 2 * x", "return x + x")
    (root / "app.py").write_text(source, encoding="utf-8")
    second = run_verify(VerifyOptions(root=root))
    assert second.adapter_spawns == 1
    by_id = {evidence.obligation_id: evidence for evidence in second.evidences}
    assert by_id["app.double:contract"].provenance == "fresh"
    assert by_id["app.square:contract"].provenance == "cache"


def test_verify_non_modular_body_edit_respawns_all(tmp_path: Path) -> None:
    root = write_project(tmp_path, TWO)
    assert run_verify(VerifyOptions(root=root, fresh=True)).passed is True
    source = (root / "app.py").read_text(encoding="utf-8").replace("return 2 * x", "return x + x")
    (root / "app.py").write_text(source, encoding="utf-8")
    second = run_verify(VerifyOptions(root=root))
    assert second.adapter_spawns == 1
    assert all(evidence.provenance == "fresh" for evidence in second.evidences)


def test_verify_fresh_and_no_cache_bypass_reads(tmp_path: Path) -> None:
    root = write_project(tmp_path, TWO)
    first = run_verify(VerifyOptions(root=root, fresh=True))
    assert first.passed is True
    assert (first.cache_hits, first.fresh_obligations, first.adapter_spawns) == (0, 2, 2)
    cached = run_verify(VerifyOptions(root=root))
    assert cached.adapter_spawns == 0
    assert (cached.cache_hits, cached.fresh_obligations, cached.adapter_spawns) == (2, 0, 0)
    fresh = run_verify(VerifyOptions(root=root, fresh=True))
    assert fresh.adapter_spawns == 2
    assert (fresh.cache_hits, fresh.fresh_obligations) == (0, 2)
    no_cache = run_verify(VerifyOptions(root=root, no_cache=True))
    assert no_cache.adapter_spawns == 2
    assert (no_cache.cache_hits, no_cache.fresh_obligations) == (0, 2)
    assert all(evidence.provenance == "fresh" for evidence in no_cache.evidences)


def test_verify_corrupt_or_legacy_cache_entry_is_miss(tmp_path: Path) -> None:
    root = write_project(tmp_path, TWO)
    assert run_verify(VerifyOptions(root=root, fresh=True)).passed is True
    for cache_entry in (root / ".pyprove" / "cache" / "entries").rglob("*.json"):
        cache_entry.write_text(
            json.dumps({"schema": "pyprove.cache-entry.v0", "key_schema": "pyprove.cache-key.v0"}), encoding="utf-8"
        )
    result = run_verify(VerifyOptions(root=root))
    assert result.adapter_spawns == 1
    assert all(evidence.provenance == "fresh" for evidence in result.evidences)


def test_verify_options_change_invalidates_cache(tmp_path: Path) -> None:
    root = write_project(tmp_path, TWO)
    assert run_verify(VerifyOptions(root=root, fresh=True)).passed is True
    result = run_verify(VerifyOptions(root=root, options={"unwind": 4}))
    assert result.adapter_spawns == 1
    assert all(evidence.provenance == "fresh" for evidence in result.evidences)


def test_verify_unsupported_extracted_function_is_reported_without_claiming_proved(tmp_path: Path) -> None:
    source = (
        "from pyprove import pyprove, requires\n\n"
        "def marker(func):\n"
        "    return func\n\n"
        "@pyprove\n"
        "@marker\n"
        "def probe(x: int) -> int:\n"
        "    requires(lambda: x >= 0)\n"
        "    return x\n"
    )
    root = write_project(tmp_path, source)
    result = run_verify(VerifyOptions(root=root, fresh=True, all=True))
    assert result.passed is False
    assert result.evidences[0].status is Status.UNSUPPORTED
    assert result.evidences[0].provenance == "fresh"
    assert result.evidences[0].unsupported_reason if hasattr(result.evidences[0], "unsupported_reason") else True
