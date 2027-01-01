"""Dataclasses for parameters, contracts and extracted function records."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pyprove.digest import digest_obj


@dataclass(frozen=True, slots=True)
class Param:
    """One function parameter and its annotation text."""

    name: str
    ty: str

    def to_dict(self) -> dict[str, str]:
        """Return the JSON-serializable parameter mapping."""
        return {"name": self.name, "ty": self.ty}


@dataclass(frozen=True, slots=True)
class TargetConfig:
    """Extracted @pyprove target options and declarations."""

    backend: str | None = None
    backends: tuple[str, ...] = ()
    timeout_ms: int | None = None
    preflight: bool | None = None
    options: tuple[tuple[str, object], ...] = ()
    pure: bool = False
    predicate: bool = False
    enabled: bool = True

    def options_dict(self) -> dict[str, object]:
        """Return the validated target options mapping."""
        return dict(self.options)

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable target mapping."""
        return {
            "backend": self.backend,
            "backends": list(self.backends),
            "timeout_ms": self.timeout_ms,
            "preflight": self.preflight,
            "options": self.options_dict(),
            "pure": self.pure,
            "predicate": self.predicate,
            "enabled": self.enabled,
        }

    def merged(self, override: TargetConfig) -> TargetConfig:
        """Merge method overrides over class-level defaults."""
        merged_options = self.options_dict()
        merged_options.update(override.options_dict())
        if override.backend is not None:
            backend: str | None = override.backend
            backends: tuple[str, ...] = ()
        elif override.backends:
            backend = None
            backends = override.backends
        else:
            backend = self.backend
            backends = self.backends
        return TargetConfig(
            backend=backend,
            backends=backends,
            timeout_ms=override.timeout_ms if override.timeout_ms is not None else self.timeout_ms,
            preflight=override.preflight if override.preflight is not None else self.preflight,
            options=tuple(sorted(merged_options.items())),
            pure=override.pure or self.pure,
            predicate=override.predicate or self.predicate,
            enabled=override.enabled or self.enabled,
        )


@dataclass(frozen=True, slots=True)
class ContractRecord:
    """Extracted canonical contract clause with source location and digest."""

    kind: str
    ordinal: int
    expression: str
    canonical: str
    digest: str
    file: str
    line: int
    column: int
    loop: int | None = None

    def digest_payload(self) -> dict[str, Any]:
        """Return the canonical clause fields included in bundle digests."""
        data: dict[str, Any] = {
            "kind": self.kind,
            "ordinal": self.ordinal,
            "canonical": self.canonical,
            "digest": self.digest,
        }
        if self.loop is not None:
            data["loop"] = self.loop
        return data

    def contract_id(self, item_path: str) -> str:
        """Return the stable contract identifier for an item path."""
        return f"{item_path}:{self.kind}:{self.ordinal}"

    def to_dict(self, item_path: str) -> dict[str, Any]:
        """Return the JSON-serializable contract mapping."""
        data: dict[str, Any] = {
            "contract_id": self.contract_id(item_path),
            "kind": self.kind,
            "ordinal": self.ordinal,
            "predicate": self.expression,
            "canonical": self.canonical,
            "digest": self.digest,
            "source": {"file": self.file, "line": self.line, "column": self.column},
        }
        if self.loop is not None:
            data["loop"] = self.loop
        return data


@dataclass(frozen=True, slots=True)
class FunctionRecord:
    """Extracted function signature, implementation digest and contracts."""

    module: str
    name: str
    qualname: str
    path: str
    line: int
    column: int
    params: tuple[Param, ...]
    return_type: str | None
    contracts: tuple[ContractRecord, ...]
    implementation_digest: str
    supported: bool
    unsupported_reason: str | None
    eligible: bool = True
    target: TargetConfig | None = None
    class_name: str | None = None
    method_kind: str | None = None
    features: tuple[str, ...] = ()

    @property
    def item_path(self) -> str:
        """Return the qualified function item path."""
        return f"{self.module}.{self.qualname}" if self.module else self.qualname

    @property
    def obligation_id(self) -> str:
        """Return the stable proof obligation identifier."""
        return f"{self.item_path}:contract"

    @property
    def has_contracts(self) -> bool:
        """Return whether the function has any extracted contract clause."""
        return bool(self.contracts)

    def contract_ids(self) -> tuple[str, ...]:
        """Return contract identifiers for all clauses in order."""
        return tuple(contract.contract_id(self.item_path) for contract in self.contracts)

    @property
    def item_kind(self) -> str:
        """Return the obligation item kind."""
        return "method" if self.class_name is not None else "function"

    @property
    def required_features(self) -> frozenset[str]:
        """Return v2 clause kinds and features needed by this obligation."""
        features = set(self.features)
        features.update(contract.kind for contract in self.contracts)
        if self.class_name is not None:
            features.update({"methods", "classes"})
        return frozenset(features)

    @property
    def bundle_digest(self) -> str:
        """Return the digest of the ordered contract bundle and target options."""
        clauses = [clause.digest_payload() for clause in self.contracts]
        if self.target is None:
            return digest_obj(clauses)
        return digest_obj({"target": self.target.to_dict(), "clauses": clauses})

    def signature_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable function signature."""
        return {
            "params": [param.to_dict() for param in self.params],
            "return_type": self.return_type,
        }

    def obligation_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable obligation request."""
        return {
            "obligation_id": self.obligation_id,
            "contract_id": self.obligation_id,
            "contract_ids": list(self.contract_ids()),
            "contract_digest": self.bundle_digest,
            "module": self.module,
            "item_path": self.item_path,
            "item_kind": self.item_kind,
            "class_name": self.class_name,
            "method_kind": self.method_kind,
            "signature": self.signature_dict(),
            "source": {"file": self.path, "line": self.line, "column": self.column},
            "contracts": [contract.to_dict(self.item_path) for contract in self.contracts],
            "target": None if self.target is None else self.target.to_dict(),
            "features": list(self.features),
            "supported": self.supported,
            "unsupported_reason": self.unsupported_reason,
        }

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable function record."""
        return {
            "id": self.item_path,
            "module": self.module,
            "name": self.name,
            "qualname": self.qualname,
            "path": self.path,
            "line": self.line,
            "column": self.column,
            "signature": self.signature_dict(),
            "contracts": [contract.to_dict(self.item_path) for contract in self.contracts],
            "implementation_digest": self.implementation_digest,
            "bundle_digest": self.bundle_digest,
            "target": None if self.target is None else self.target.to_dict(),
            "class_name": self.class_name,
            "method_kind": self.method_kind,
            "features": list(self.features),
            "supported": self.supported,
            "unsupported_reason": self.unsupported_reason,
            "eligible": self.eligible,
        }


@dataclass(frozen=True, slots=True)
class FieldRecord:
    """Typed field of a class or dataclass used by contract typing."""

    name: str
    ty: str

    def to_dict(self) -> dict[str, str]:
        """Return the JSON-serializable field mapping."""
        return {"name": self.name, "ty": self.ty}


@dataclass(frozen=True, slots=True)
class ClassRecord:
    """Extracted class or struct type with fields and optional invariant."""

    module: str
    name: str
    qualname: str
    path: str
    line: int
    column: int
    fields: tuple[FieldRecord, ...]
    invariants: tuple[ContractRecord, ...]
    decorated: bool
    struct: bool
    methods: tuple[str, ...] = ()

    @property
    def item_path(self) -> str:
        """Return the qualified class item path."""
        return f"{self.module}.{self.qualname}" if self.module else self.qualname

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON-serializable class record."""
        return {
            "id": self.item_path,
            "module": self.module,
            "name": self.name,
            "qualname": self.qualname,
            "path": self.path,
            "line": self.line,
            "column": self.column,
            "fields": [field.to_dict() for field in self.fields],
            "invariants": [invariant.to_dict(self.item_path) for invariant in self.invariants],
            "decorated": self.decorated,
            "struct": self.struct,
            "methods": list(self.methods),
        }
