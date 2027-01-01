"""Canonical project manifest model and JSON serialization."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pyprove.digest import canonical_json, digest_obj
from pyprove.grammar import CANONICAL_VERSION, CONTRACT_VERSION

if TYPE_CHECKING:
    from pyprove.diagnostics import Diagnostic
    from pyprove.extract import ExtractionResult
    from pyprove.models import ClassRecord, FunctionRecord

MANIFEST_SCHEMA = "pyprove.manifest.v2"


@dataclass(frozen=True, slots=True)
class Manifest:
    """Canonical manifest of extracted functions, digests and diagnostics."""

    schema: str
    canonical_version: str
    functions: tuple[FunctionRecord, ...]
    diagnostics: tuple[Diagnostic, ...]
    files: tuple[str, ...]
    closure_digest: str
    declarations_digest: str
    static_closed: bool
    classes: tuple[ClassRecord, ...] = ()
    contract_version: str = CONTRACT_VERSION

    @property
    def has_errors(self) -> bool:
        """Return whether the manifest contains error diagnostics."""
        return any(diagnostic.severity == "error" for diagnostic in self.diagnostics)

    @property
    def obligations(self) -> tuple[FunctionRecord, ...]:
        """Return contracted functions that are supported by the v0 subset."""
        return tuple(record for record in self.functions if record.has_contracts and record.supported)

    def find_function(self, item_path: str) -> FunctionRecord | None:
        """Find a function record by its item path."""
        for record in self.functions:
            if record.item_path == item_path:
                return record
        return None

    def environment_digest_for(self, item_path: str) -> str:
        """Digest declarations and other function contracts for modular caching."""
        others = [
            {
                "id": record.item_path,
                "signature": record.signature_dict(),
                "bundle_digest": record.bundle_digest,
            }
            for record in self.functions
            if record.item_path != item_path and record.has_contracts
        ]
        return digest_obj(
            {
                "declarations_digest": self.declarations_digest,
                "function_contracts": sorted(others, key=lambda item: str(item["id"])),
            }
        )

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable manifest mapping."""
        return {
            "schema": self.schema,
            "contract_version": self.contract_version,
            "canonical_version": self.canonical_version,
            "files": list(self.files),
            "closure_digest": self.closure_digest,
            "declarations_digest": self.declarations_digest,
            "static_closed": self.static_closed,
            "functions": [record.to_dict() for record in self.functions],
            "classes": [record.to_dict() for record in self.classes],
            "diagnostics": [diagnostic.to_dict() for diagnostic in self.diagnostics],
        }

    def to_json(self) -> str:
        """Return the canonical JSON encoding of the manifest."""
        return canonical_json(self.to_dict())


def build_manifest(result: ExtractionResult) -> Manifest:
    """Build a canonical manifest from an extraction result."""
    return Manifest(
        schema=MANIFEST_SCHEMA,
        canonical_version=CANONICAL_VERSION,
        functions=result.functions,
        diagnostics=result.diagnostics,
        files=result.files,
        closure_digest=result.closure_digest,
        declarations_digest=result.declarations_digest,
        static_closed=result.static_closed,
        classes=result.classes,
        contract_version=CONTRACT_VERSION,
    )
