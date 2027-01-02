"""Real-backends workflow verifies dogfood proof."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_real_backends_workflow_runs_dogfood_proof() -> None:
    text = (REPO_ROOT / ".github" / "workflows" / "real-backends.yml").read_text(encoding="utf-8")
    assert "scripts/check_dogfood_proof.py" in text
    assert (REPO_ROOT / "scripts" / "check_dogfood_proof.py").is_file()
