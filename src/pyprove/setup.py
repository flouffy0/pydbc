"""Setup command validation and managed-config checks."""

from __future__ import annotations

import tomllib
from typing import TYPE_CHECKING, Any

from pyprove.errors import ConfigError

if TYPE_CHECKING:
    from pathlib import Path

SUPPORTED_BACKENDS = frozenset({"touchstone"})
MANAGED_BEGIN = "# pyprove setup begin"
MANAGED_END = "# pyprove setup end"


def _load_pyproject(path: Path) -> tuple[str, dict[str, Any]]:
    if not path.is_file():
        return "", {}
    text = path.read_text(encoding="utf-8")
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        msg = f"cannot parse {path}: {exc}"
        raise ConfigError(msg, code="PYPROVE-SETUP-CONFIG") from exc
    return text, data


def _has_tool_pyprove(data: dict[str, Any]) -> bool:
    tool = data.get("tool")
    return isinstance(tool, dict) and "pyprove" in tool


def _is_managed_block_only(text: str, data: dict[str, Any]) -> bool:
    if not _has_tool_pyprove(data):
        return True
    start = text.find(MANAGED_BEGIN)
    if start == -1:
        return False
    end = text.find(MANAGED_END, start + len(MANAGED_BEGIN))
    if end == -1:
        return False
    remainder = text[:start] + text[end + len(MANAGED_END) :]
    try:
        remainder_data = tomllib.loads(remainder)
    except tomllib.TOMLDecodeError:
        return False
    return not _has_tool_pyprove(remainder_data)


def _validate_config(root: Path) -> None:
    pyproject = root / "pyproject.toml"
    text, data = _load_pyproject(pyproject)
    if _is_managed_block_only(text, data):
        return
    msg = (
        f"{pyproject} contains an existing [tool.pyprove] table that is not managed by pyprove setup; "
        "refusing to modify it"
    )
    raise ConfigError(msg, code="PYPROVE-SETUP-CONFIG")


def run_setup(
    root: Path,
    *,
    backend: str | None = None,
    profile: str | None = None,
    check: bool = False,
) -> int:
    """Validate setup arguments and config without installing or writing anything."""
    _ = (profile, check)
    if backend is not None and backend not in SUPPORTED_BACKENDS:
        known = ", ".join(sorted(SUPPORTED_BACKENDS))
        msg = f"unknown setup backend {backend!r}; supported backends: {known}"
        raise ConfigError(msg, code="PYPROVE-SETUP-BACKEND")
    _validate_config(root)
    return 0
