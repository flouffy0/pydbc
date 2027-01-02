"""pyprove cache clear safety."""

from __future__ import annotations

from typing import TYPE_CHECKING

from tests.conftest import run_cli, write_project

if TYPE_CHECKING:
    from pathlib import Path

SOURCE = "from pyprove import pyprove, requires\n\n@pyprove\ndef f(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x\n"


def test_cache_clear_removes_project_cache_only(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    cache = root / ".pyprove" / "cache"
    cache.mkdir(parents=True)
    (cache / "entry.json").write_text("{}", encoding="utf-8")
    outside = tmp_path / "outside.txt"
    outside.write_text("keep", encoding="utf-8")
    code, _out, err = run_cli("cache", "clear", str(root), "--format", "json")
    assert code == 0, err
    assert not cache.exists()
    assert outside.read_text(encoding="utf-8") == "keep"
