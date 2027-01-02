"""Safely remove the configured project cache directory."""

from __future__ import annotations

import json
import shutil
import sys
from typing import TYPE_CHECKING

from pyprove.config import load_config
from pyprove.errors import ConfigError

if TYPE_CHECKING:
    from pathlib import Path

_SAFE_CODE = "PYPROVE-CACHE-SAFE"


def _safe_cache_dir(root: Path, cache_dir: Path) -> Path:
    resolved_root = root.resolve()
    resolved_cache = cache_dir.resolve()
    if resolved_cache == resolved_root:
        msg = f"refusing to clear cache directory {resolved_cache}: it resolves to the project root"
        raise ConfigError(msg, code=_SAFE_CODE)
    if not resolved_cache.is_relative_to(resolved_root):
        msg = f"refusing to clear cache directory {resolved_cache}: it resolves outside project root {resolved_root}"
        raise ConfigError(msg, code=_SAFE_CODE)
    if cache_dir.is_symlink():
        msg = f"refusing to clear cache directory {cache_dir}: it is a symbolic link"
        raise ConfigError(msg, code=_SAFE_CODE)
    current = resolved_cache
    while current != resolved_root:
        if current.is_symlink():
            msg = f"refusing to clear cache directory {resolved_cache}: path contains a symbolic link"
            raise ConfigError(msg, code=_SAFE_CODE)
        current = current.parent
    return resolved_cache


def _count_files(directory: Path) -> int:
    return sum(1 for item in directory.rglob("*") if item.is_file() or item.is_symlink())


def clear_cache(path: str | Path = ".", *, output_format: str = "human") -> int:
    """Remove the configured project cache directory and report the result."""
    config = load_config(path)
    cache_dir = _safe_cache_dir(config.root, config.cache_dir)
    existed = cache_dir.exists()
    removed_files = 0
    if existed:
        if not cache_dir.is_dir():
            msg = f"refusing to clear cache path {cache_dir}: it is not a directory"
            raise ConfigError(msg, code=_SAFE_CODE)
        removed_files = _count_files(cache_dir)
        shutil.rmtree(cache_dir)
    if output_format == "json":
        payload = {
            "cache_dir": str(cache_dir),
            "removed_files": removed_files,
            "existed": existed,
        }
        text = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
    else:
        text = f"cache clear path={cache_dir} removed_files={removed_files} existed={str(existed).lower()}\n"
    sys.stdout.write(text)
    return 0
