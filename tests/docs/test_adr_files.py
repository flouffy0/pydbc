"""Repository ADR files exist with required fields."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_adr_0026_to_0033_exist_with_status_and_rules() -> None:
    adr_dir = REPO_ROOT / "docs" / "adr"
    assert (adr_dir / "README.md").is_file()
    for number in range(26, 34):
        matches = sorted(adr_dir.glob(f"{number:04d}-*.md"))
        assert len(matches) == 1, number
        text = matches[0].read_text(encoding="utf-8")
        assert "status: accepted" in text
        assert "## Rules" in text
