"""Falsification gate mode docs."""

from __future__ import annotations

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_status_and_cli_docs_explain_no_counterexample() -> None:
    status = (REPO_ROOT / "docs" / "statuses.md").read_text(encoding="utf-8")
    cli = (REPO_ROOT / "docs" / "cli.md").read_text(encoding="utf-8")
    assert "no_counterexample" in status and "not a proof" in status.lower()  # noqa: PT018
    assert "--require no-counterexample" in cli
