"""Scaffold a minimal zero-dependency pyprove project."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from pyprove.errors import ConfigError

if TYPE_CHECKING:
    from pathlib import Path

PYPROJECT_TEMPLATE = """# Configure a proof backend with: pyprove setup
[project]
name = "pyprove-project"
version = "0.1.0"
"""

APP_TEMPLATE = """from pyprove import ensures, pyprove, requires, result


@pyprove
def double(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= x)
    return 2 * x
"""


def _check_target(root: Path) -> None:
    if root.exists() and not root.is_dir():
        msg = f"{root} exists and is not a directory; refusing to scaffold"
        raise ConfigError(msg, code="PYPROVE-INIT-EXISTS")
    if root.exists() and any(root.iterdir()):
        msg = f"{root} is not empty; refusing to overwrite existing files"
        raise ConfigError(msg, code="PYPROVE-INIT-EXISTS")


def run_init(path: Path) -> int:
    """Create a minimal pyprove project at path and print next commands."""
    root = path
    _check_target(root)
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text(PYPROJECT_TEMPLATE, encoding="utf-8")
    (root / "app.py").write_text(APP_TEMPLATE, encoding="utf-8")
    sys.stdout.write(
        f"Initialized pyprove project in {root}\nNext steps:\n  pyprove setup {root}\n  pyprove verify {root}\n"
    )
    return 0
