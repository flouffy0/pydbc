"""Conservative on-disk cache for proved evidence and adapter descriptors."""

from __future__ import annotations

import contextlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from pyprove.status import Evidence

CACHE_ENTRY_SCHEMA = "pyprove.cache-entry.v1"
CACHE_KEY_SCHEMA = "pyprove.cache-key.v1"
DESCRIPTOR_SCHEMA = "pyprove.adapter-descriptor.v1"


class CacheStore:
    """Read and write cache entries below a configured cache root."""

    def __init__(self, root: str | Path) -> None:
        """Initialize the cache directory layout under root."""
        self.root = Path(root)
        self.entries = self.root / "entries"
        self.adapters = self.root / "adapters"

    @staticmethod
    def _key_filename(key: str) -> str:
        return key.removeprefix("sha256:") if key.startswith("sha256:") else key

    def _atomic_write(self, path: Path, payload: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True) + "\n"
        fd, temporary = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(encoded)
                handle.flush()
                os.fsync(handle.fileno())
            Path(temporary).replace(path)
        except BaseException:
            with contextlib.suppress(OSError):
                Path(temporary).unlink()
            raise

    def _read_json(self, path: Path) -> dict[str, Any] | None:
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return None
        return raw if isinstance(raw, dict) else None

    def read_entry(self, key: str) -> Evidence | None:
        """Return cached proved evidence for key, or None when absent or invalid."""
        filename = self._key_filename(key)
        path = self.entries / filename[:2] / f"{filename}.json"
        payload = self._read_json(path)
        if (
            payload is None
            or payload.get("schema") != CACHE_ENTRY_SCHEMA
            or payload.get("key_schema") != CACHE_KEY_SCHEMA
            or payload.get("key") != key
        ):
            return None
        evidence_raw = payload.get("evidence")
        if not isinstance(evidence_raw, dict):
            return None
        try:
            evidence = Evidence.from_dict(evidence_raw)
        except (KeyError, ValueError, TypeError):
            return None
        if evidence.provenance != "fresh":
            return None
        return evidence

    def write_entry(self, key: str, evidence: Evidence) -> bool:
        """Persist evidence for key unless it is an error result."""
        if evidence.status.value == "error":
            return False
        filename = self._key_filename(key)
        path = self.entries / filename[:2] / f"{filename}.json"
        payload = {
            "schema": CACHE_ENTRY_SCHEMA,
            "key_schema": CACHE_KEY_SCHEMA,
            "key": key,
            "obligation_id": evidence.obligation_id,
            "evidence": evidence.to_dict(),
        }
        try:
            self._atomic_write(path, payload)
        except OSError:
            return False
        return True

    def read_descriptor(self, fingerprint: str) -> dict[str, Any] | None:
        """Return the cached adapter descriptor for a fingerprint, if valid."""
        filename = self._key_filename(fingerprint)
        payload = self._read_json(self.adapters / f"{filename}.json")
        if payload is None or payload.get("schema") != DESCRIPTOR_SCHEMA:
            return None
        descriptor = payload.get("descriptor")
        return descriptor if isinstance(descriptor, dict) else None

    def write_descriptor(self, fingerprint: str, descriptor: dict[str, Any]) -> bool:
        """Persist an adapter descriptor for a fingerprint."""
        filename = self._key_filename(fingerprint)
        payload = {"schema": DESCRIPTOR_SCHEMA, "fingerprint": fingerprint, "descriptor": descriptor}
        try:
            self._atomic_write(self.adapters / f"{filename}.json", payload)
        except OSError:
            return False
        return True
