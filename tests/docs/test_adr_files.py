"""Repository ADR files exist with required fields."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_adr_0026_superseded_and_0034_accepted() -> None:
    adr_dir = REPO_ROOT / "docs" / "adr"
    adr26 = next(iter(sorted(adr_dir.glob("0026-*.md"))))
    adr34 = next(iter(sorted(adr_dir.glob("0034-*.md"))))
    assert "status: superseded by 0034" in adr26.read_text(encoding="utf-8")
    text34 = adr34.read_text(encoding="utf-8")
    assert "status: accepted" in text34
    assert "## Rules" in text34


def test_adr_0027_to_0033_exist_with_status_and_rules() -> None:
    adr_dir = REPO_ROOT / "docs" / "adr"
    assert (adr_dir / "README.md").is_file()
    for number in range(27, 34):
        matches = sorted(adr_dir.glob(f"{number:04d}-*.md"))
        assert len(matches) == 1, number
        text = matches[0].read_text(encoding="utf-8")
        assert "status: accepted" in text
        assert "## Rules" in text
