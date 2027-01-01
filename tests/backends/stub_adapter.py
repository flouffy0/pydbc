"""Hermetic stub adapter used to exercise the backend corpus runner.

This module is not a proof backend. It only speaks pyprove-adapter/1 so the
corpus pipeline, classification and CPython replay can be tested without any
real prover installed.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

PROTOCOL = "pyprove-adapter/1"
COMPLETE_SCOPE = {
    "termination": "proved",
    "exceptions": "none",
    "integers": "exact",
    "floats": "ieee754",
    "aliasing": "none",
    "mutation": "none",
    "environment": "closed",
    "python_version": "3.13.0",
    "platform": "stub",
}


def _describe(backend: str, strength: str) -> dict[str, Any]:
    return {
        "adapter": {"id": "corpus-stub", "version": "0.1.0"},
        "backends": [
            {
                "id": backend,
                "version": "stub-0.1.0",
                "proof_strength": strength,
                "solver": {"id": "stub", "version": "0.1.0"},
            }
        ],
        "capabilities": {
            "contract_features": [
                "classes",
                "class_invariant",
                "connectives",
                "ensures",
                "exists",
                "forall",
                "iff",
                "implies",
                "invariants",
                "let",
                "loops",
                "methods",
                "old",
                "quantifiers",
                "recursive_variant",
                "requires",
                "result",
                "structs",
                "typed",
                "typed_literals",
                "variants",
            ],
            "item_kinds": ["function", "method"],
            "v2_features": [
                "classes",
                "class_invariant",
                "connectives",
                "ensures",
                "field_access",
                "instance_methods",
                "invariant",
                "let",
                "loop_invariants",
                "loops",
                "methods",
                "old",
                "predicate",
                "pure",
                "pure_calls",
                "quantifiers",
                "recursion",
                "requires",
                "result",
                "structs",
                "type_domain_quantifiers",
                "typed_literals",
                "variant",
                "variant_measure",
                "variants",
            ],
            "proof_strength": {"contract": strength},
            "reports_assumptions": True,
            "reports_trusted_items": True,
            "modular_callee_contracts": False,
            "translation_id": "corpus-stub.v2",
            "supports_fresh": True,
            "no_cheating_mode": {"available": False},
        },
    }


def _evidence(obligation: dict[str, Any], options: dict[str, Any]) -> dict[str, Any]:
    status = str(options.get("corpus_status", "unknown"))
    message = str(options.get("corpus_message", ""))
    scope = COMPLETE_SCOPE if status in {"proved", "bounded_proved"} else None
    bounds = {"unwind": 1} if status == "bounded_proved" else None
    diagnostics: list[dict[str, Any]] = []
    if message:
        diagnostics.append({"code": f"CORPUS-STUB-{status.upper()}", "message": message})
    return {
        "obligation_id": obligation["obligation_id"],
        "contract_id": obligation.get("contract_id", obligation["obligation_id"]),
        "contract_ids": obligation.get("contract_ids", []),
        "contract_digest": obligation.get("contract_digest", ""),
        "status": status,
        "guarantee_scope": scope,
        "bounds": bounds,
        "assumptions": [],
        "trusted_items": [],
        "diagnostics": diagnostics,
        "translation_id": "corpus-stub.v2",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--backend", default="stub")
    parser.add_argument("--strength", default="unbounded", choices=("unbounded", "bounded", "runtime", "none"))
    args = parser.parse_args(argv)
    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        method = request.get("method")
        if method == "describe":
            result = _describe(args.backend, args.strength)
        elif method == "verify":
            params = request.get("params", {})
            options = params.get("options", {}) if isinstance(params, dict) else {}
            obligations = params.get("obligations", []) if isinstance(params, dict) else []
            result = {
                "results": [
                    _evidence(obligation, options if isinstance(options, dict) else {}) for obligation in obligations
                ]
            }
        else:
            result = {"error": "unknown method"}
        frame = {
            "protocol": PROTOCOL,
            "id": request.get("id"),
            "result": result,
        }
        sys.stdout.write(json.dumps(frame, sort_keys=True, separators=(",", ":")) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
