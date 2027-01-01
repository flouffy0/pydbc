"""Deterministic cache key and environment snapshot construction."""

from __future__ import annotations

import hashlib
import os
import platform
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pyprove.cache import CACHE_KEY_SCHEMA
from pyprove.digest import digest_obj
from pyprove.protocol import AdapterDescriptor, expand_command

if TYPE_CHECKING:
    from collections.abc import Mapping

    from pyprove.manifest import Manifest
    from pyprove.models import FunctionRecord

_ALLOWED_ENV = ("PYTHONHASHSEED", "TZ", "LC_ALL", "LANG", "SOURCE_DATE_EPOCH")
_MAX_FINGERPRINT_FILE_BYTES = 5_000_000


def adapter_fingerprint(command: tuple[str, ...], root: Path) -> str:
    """Return a digest of the resolved command and referenced executable files."""
    expanded = expand_command(command, root)
    files: dict[str, str] = {}
    for item in expanded:
        candidate = Path(item)
        if not candidate.is_absolute():
            candidate = root / candidate
        try:
            if candidate.is_file() and candidate.stat().st_size <= _MAX_FINGERPRINT_FILE_BYTES:
                files[str(item)] = "sha256:" + hashlib.sha256(candidate.read_bytes()).hexdigest()
        except OSError:
            continue
    return digest_obj({"command": expanded, "files": files})


def environment_snapshot(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """Return the allowlisted environment variables from the snapshot source."""
    source = os.environ if env is None else env
    return {name: source[name] for name in _ALLOWED_ENV if name in source}


def build_cache_key(  # noqa: PLR0913 - cache key inputs are explicit keyword API
    record: FunctionRecord,
    manifest: Manifest,
    descriptor: AdapterDescriptor,
    backend_id: str,
    options: dict[str, Any],
    *,
    modular: bool,
    static_closed: bool,
    adapter_digest: str,
    ty_version: str = "unknown",
    env: Mapping[str, str] | None = None,
) -> str:
    """Build the complete cache key for one function obligation."""
    backend = descriptor.backend(backend_id)
    use_modular = modular and static_closed
    dependency_mode = "modular_environment" if use_modular else "conservative_source_closure"
    dependency_digest = manifest.environment_digest_for(record.item_path) if use_modular else manifest.closure_digest
    capabilities = descriptor.capabilities
    document: dict[str, Any] = {
        "schema": CACHE_KEY_SCHEMA,
        "obligation": {
            "obligation_id": record.obligation_id,
            "contract_id": record.obligation_id,
            "contract_ids": list(record.contract_ids()),
            "contract_digest": record.bundle_digest,
            "item_path": record.item_path,
            "item_kind": "function",
            "signature": record.signature_dict(),
        },
        "implementation": {
            "implementation_digest": record.implementation_digest,
            "dependency_mode": dependency_mode,
            "dependency_digest": dependency_digest,
            "closure_digest": None if use_modular else manifest.closure_digest,
            "static_closed": manifest.static_closed,
        },
        "python": {
            "implementation": platform.python_implementation(),
            "version": sys.version,
            "platform": sys.platform,
            "machine": platform.machine(),
        },
        "tools": {
            "adapter_id": descriptor.adapter_id,
            "adapter_version": descriptor.adapter_version,
            "adapter_digest": adapter_digest,
            "backend_id": backend.id,
            "backend_version": backend.version,
            "proof_strength": backend.proof_strength,
            "solver_id": backend.solver_id,
            "solver_version": backend.solver_version,
            "translation_id": capabilities.get("translation_id"),
            "v2_features": capabilities.get("v2_features"),
            "modular_callee_contracts": capabilities.get("modular_callee_contracts"),
            "reports_assumptions": capabilities.get("reports_assumptions"),
            "reports_trusted_items": capabilities.get("reports_trusted_items"),
            "supports_fresh": capabilities.get("supports_fresh"),
            "options": options,
            "ty_version": ty_version,
        },
        "environment": environment_snapshot(env),
    }
    return digest_obj(document)
