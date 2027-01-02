"""Public API and stability surface inventory."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pyprove
from pyprove.adapters import crosshair as crosshair_adapter
from pyprove.adapters import esbmc as esbmc_adapter
from pyprove.adapters import mock as mock_adapter
from pyprove.adapters import nagini as nagini_adapter
from pyprove.adapters import touchstone as touchstone_adapter
from pyprove.adapters.crosshair import PROTOCOL as CROSSHAIR_PROTOCOL
from pyprove.adapters.esbmc import PROTOCOL as ESBMC_PROTOCOL
from pyprove.cli import _build_parser

REPO_ROOT = Path(__file__).resolve().parents[1]

EXPECTED_EXPORTS = {
    "CONTRACT_ATTR",
    "PYPROVE_TARGET_ATTR",
    "ContractBundle",
    "ContractClause",
    "PyproveTarget",
    "SpecificationUsageError",
    "ensures",
    "exists",
    "forall",
    "get_contracts",
    "get_pyprove_target",
    "iff",
    "implies",
    "invariant",
    "let",
    "old",
    "pyprove",
    "requires",
    "result",
    "typed",
    "variant",
}

EXPECTED_CLI_COMMANDS = {"manifest", "verify", "diff", "retirement", "setup", "init", "doctor", "cache", "adapter"}


def test_stability_and_api_docs_exist() -> None:
    assert (REPO_ROOT / "docs" / "stability.md").is_file()
    assert (REPO_ROOT / "docs" / "api.md").is_file()


def test_public_exports_are_inventoried() -> None:
    expected = {
        "CONTRACT_ATTR",
        "PYPROVE_TARGET_ATTR",
        "ContractBundle",
        "ContractClause",
        "PyproveTarget",
        "SpecificationUsageError",
        "ensures",
        "exists",
        "forall",
        "get_contracts",
        "get_pyprove_target",
        "iff",
        "implies",
        "invariant",
        "let",
        "old",
        "pyprove",
        "requires",
        "result",
        "typed",
        "variant",
    }
    assert expected == EXPECTED_EXPORTS
    assert set(pyprove.__all__) == expected
    api_doc = (REPO_ROOT / "docs" / "api.md").read_text(encoding="utf-8")
    for name in sorted(expected):
        assert f"`{name}`" in api_doc, name


def test_adapter_protocol_and_cli_commands_are_stable() -> None:
    assert CROSSHAIR_PROTOCOL == ESBMC_PROTOCOL == "pyprove-adapter/1"
    assert (
        mock_adapter.PROTOCOL
        == crosshair_adapter.PROTOCOL
        == esbmc_adapter.PROTOCOL
        == touchstone_adapter.PROTOCOL
        == nagini_adapter.PROTOCOL
        == "pyprove-adapter/1"
    )
    parser = _build_parser()
    subparsers = parser._subparsers
    assert subparsers is not None
    choices = subparsers._group_actions[0].choices
    assert choices is not None
    assert set(choices) == EXPECTED_CLI_COMMANDS


def test_project_python_and_dependency_policy() -> None:
    project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert project["requires-python"] == ">=3.12"
    assert project["dependencies"] == []
    stability = (REPO_ROOT / "docs" / "stability.md").read_text(encoding="utf-8")
    for version in ("3.12", "3.13", "3.14"):
        assert version in stability
    for os_name in ("Linux", "macOS", "Windows"):
        assert os_name in stability
