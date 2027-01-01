"""Deterministic JSON serialization and SHA-256 digest helpers."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def canonical_json(value: object) -> str:
    """Return a deterministic compact JSON encoding."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def digest_text(text: str) -> str:
    """Return the sha256 digest of UTF-8 text."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def digest_obj(value: object) -> str:
    """Return the sha256 digest of the canonical JSON encoding of value."""
    return digest_text(canonical_json(value))


def digest_file(path: str | Path) -> str:
    """Return the sha256 digest of a file's bytes."""
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()
