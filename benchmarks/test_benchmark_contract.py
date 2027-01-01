"""Hermetic structural contract tests for the cache benchmark."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = REPO_ROOT / "benchmarks" / "run_benchmark.py"
SPEC = importlib.util.spec_from_file_location("pyprove_benchmark", SCRIPT)
assert SPEC is not None
assert SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[MODULE.__name__] = MODULE
SPEC.loader.exec_module(MODULE)


def test_benchmark_structural_contracts() -> None:
    """Check structural cache invariants across all benchmark scenarios."""
    records = {record.scenario: record for record in MODULE.run_benchmark()}
    cold = records["cold_proved_fresh"]
    assert cold.adapter_spawns == 2
    assert cold.passed is True
    warm = records["warm_no_change_proved"]
    assert warm.adapter_spawns == 0
    assert warm.cached_evidences == 2
    assert warm.fresh_evidences == 0
    assert warm.wall_ms <= 2000
    body = records["body_only_modular_change"]
    assert body.adapter_spawns == 1
    assert body.fresh_evidences == 1
    assert body.cached_evidences == 1
    contract = records["contract_change_modular"]
    assert contract.adapter_spawns == 1
    assert contract.fresh_evidences == 2
    options = records["backend_option_change"]
    assert options.adapter_spawns == 1
    assert options.fresh_evidences == 2
    non_proved = records["unchanged_non_proved"]
    assert non_proved.adapter_spawns == 1
    assert non_proved.fresh_evidences == 1
    assert non_proved.cached_evidences == 1
    assert non_proved.statuses["app.double:contract"] == "failed"
    assert non_proved.passed is False
    corrupt = records["corrupt_cache"]
    assert corrupt.adapter_spawns == 1
    assert corrupt.fresh_evidences == 2
