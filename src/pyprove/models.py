from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pyprove.digest import digest_obj


@dataclass(frozen=True, slots=True)
class Param:
    name: str
    ty: str

    def to_dict(self) -> dict[str, str]:
        return {"name": self.name, "ty": self.ty}


@dataclass(frozen=True, slots=True)
class ContractRecord:
    kind: str
    ordinal: int
    expression: str
    canonical: str
    digest: str
    file: str
    line: int
    column: int

    def contract_id(self, item_path: str) -> str:
        return f"{item_path}:{self.kind}:{self.ordinal}"

    def to_dict(self, item_path: str) -> dict[str, Any]:
        return {
            "contract_id": self.contract_id(item_path),
            "kind": self.kind,
            "ordinal": self.ordinal,
            "predicate": self.expression,
            "canonical": self.canonical,
            "digest": self.digest,
            "source": {"file": self.file, "line": self.line, "column": self.column},
        }


@dataclass(frozen=True, slots=True)
class FunctionRecord:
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

    @property
    def item_path(self) -> str:
        return f"{self.module}.{self.qualname}" if self.module else self.qualname

    @property
    def obligation_id(self) -> str:
        return f"{self.item_path}:contract"

    @property
    def has_contracts(self) -> bool:
        return bool(self.contracts)

    def contract_ids(self) -> tuple[str, ...]:
        return tuple(contract.contract_id(self.item_path) for contract in self.contracts)

    @property
    def bundle_digest(self) -> str:
        return digest_obj(
            [
                {"kind": clause.kind, "ordinal": clause.ordinal, "canonical": clause.canonical, "digest": clause.digest}
                for clause in self.contracts
            ]
        )

    def signature_dict(self) -> dict[str, Any]:
        return {
            "params": [param.to_dict() for param in self.params],
            "return_type": self.return_type,
        }

    def obligation_dict(self) -> dict[str, Any]:
        return {
            "obligation_id": self.obligation_id,
            "contract_id": self.obligation_id,
            "contract_ids": list(self.contract_ids()),
            "contract_digest": self.bundle_digest,
            "module": self.module,
            "item_path": self.item_path,
            "item_kind": "function",
            "signature": self.signature_dict(),
            "source": {"file": self.path, "line": self.line, "column": self.column},
            "contracts": [contract.to_dict(self.item_path) for contract in self.contracts],
            "supported": self.supported,
            "unsupported_reason": self.unsupported_reason,
        }

    def to_dict(self) -> dict[str, Any]:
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
            "supported": self.supported,
            "unsupported_reason": self.unsupported_reason,
            "eligible": self.eligible,
        }
