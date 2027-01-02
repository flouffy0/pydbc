"""SARIF code-scanning recipe."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_docs_show_sarif_upload_recipe() -> None:
    text = (REPO_ROOT / "docs" / "ci.md").read_text(encoding="utf-8") + (REPO_ROOT / "docs" / "sarif.md").read_text(
        encoding="utf-8"
    )
    assert "upload-sarif" in text
    assert "--format sarif" in text
    assert "--output" in text
