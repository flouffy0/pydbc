"""Composite action metadata sanity."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_composite_action_defines_verify_inputs_and_steps() -> None:
    text = (REPO_ROOT / "action.yml").read_text(encoding="utf-8")
    assert 'using: "composite"' in text or "using: composite" in text
    for key in ("path:", "require:", "backend:"):
        assert key in text
    assert "pyprove" in text
    assert "verify" in text
