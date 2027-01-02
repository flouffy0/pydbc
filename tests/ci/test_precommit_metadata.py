"""pre-commit hook metadata."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_precommit_hooks_define_proved_and_falsify_entries() -> None:
    text = (REPO_ROOT / ".pre-commit-hooks.yaml").read_text(encoding="utf-8")
    assert "id: pyprove" in text
    assert "id: pyprove-falsify" in text
    assert "language: python" in text
    assert "pass_filenames: false" in text
