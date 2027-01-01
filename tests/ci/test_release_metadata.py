"""Tests for release metadata validation."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_script() -> ModuleType:
    path = REPO_ROOT / "scripts" / "check_release_metadata.py"
    spec = importlib.util.spec_from_file_location("pyprove_check_release_metadata", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


check = _load_script()


def _project(tmp_path: Path, *, version: str = "0.1.0", changelog: str = "## 0.1.0 - 2026-12-31\n") -> Path:
    (tmp_path / "pyproject.toml").write_text(f'[project]\nname = "pyprove"\nversion = "{version}"\n', encoding="utf-8")
    (tmp_path / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    return tmp_path


def test_parse_version_accepts_release_triplet() -> None:
    assert str(check.parse_version("0.1.0")) == "0.1.0"
    assert check.parse_tag("v1.2.3") == check.parse_version("1.2.3")
    assert check.parse_tag("not-a-release") is None


@pytest.mark.parametrize("raw", ["1.2", "1.2.3.4", "1.2.3rc1", ""])
def test_parse_version_rejects_non_triplet_versions(raw: str) -> None:
    with pytest.raises(check.ReleaseMetadataError):
        check.parse_version(raw)


def test_evaluate_release_accepts_new_version_with_changelog(tmp_path: Path) -> None:
    root = _project(tmp_path)
    assert check.evaluate_release(root, ["v0.0.9"]) == []


def test_evaluate_release_rejects_existing_tag(tmp_path: Path) -> None:
    root = _project(tmp_path)
    errors = check.evaluate_release(root, ["v0.1.0"])
    assert any("already exists" in error for error in errors)


def test_evaluate_release_rejects_non_increasing_version(tmp_path: Path) -> None:
    root = _project(tmp_path, version="0.1.0")
    errors = check.evaluate_release(root, ["v0.2.0"])
    assert any("must be greater" in error for error in errors)


def test_evaluate_release_rejects_missing_changelog_heading(tmp_path: Path) -> None:
    root = _project(tmp_path, changelog="## 0.0.9 - 2026-12-31\n")
    errors = check.evaluate_release(root, [])
    assert any("CHANGELOG.md" in error for error in errors)


def test_evaluate_release_ignores_non_version_tags(tmp_path: Path) -> None:
    root = _project(tmp_path)
    assert check.evaluate_release(root, ["v0.1.0-rc1", "release-test"]) == []
