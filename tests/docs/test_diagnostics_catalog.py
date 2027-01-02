"""Every source diagnostic code is documented."""

from __future__ import annotations

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PREFIXES = ("PYPROVE-", "CROSSHAIR-", "ESBMC-", "TOUCHSTONE-", "NAGINI-")


def test_all_emitted_diagnostic_codes_are_documented() -> None:
    catalog = (REPO_ROOT / "docs" / "diagnostics.md").read_text(encoding="utf-8")
    pattern = re.compile(r"\"([A-Z][A-Z0-9]+-[A-Z0-9-]+)\"")
    codes: set[str] = set()
    for path in (REPO_ROOT / "src" / "pyprove").rglob("*.py"):
        for match in pattern.findall(path.read_text(encoding="utf-8")):
            if match.startswith(PREFIXES):
                codes.add(match)
    missing = sorted(code for code in codes if code not in catalog)
    assert missing == []
