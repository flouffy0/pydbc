"""CI matrix includes supported Python versions."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_ci_matrix_covers_312_to_314() -> None:
    text = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    for version in ("3.12", "3.13", "3.14"):
        assert version in text


def test_ci_runs_macos_hermetic_gate() -> None:
    text = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "macos-latest" in text


def test_ci_makes_explicit_windows_support_decision() -> None:
    text = (REPO_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    docs = (REPO_ROOT / "docs" / "ci.md").read_text(encoding="utf-8")
    assert "windows-latest" in text or "Windows" in docs
