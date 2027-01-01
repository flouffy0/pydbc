"""Mock pyprove adapter: conformance fixture only, never a real proof engine."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

PROTOCOL = "pyprove-adapter/1"
PROVED_SCOPE = {
    "termination": "proved",
    "exceptions": "none",
    "integers": "exact",
    "floats": "ieee754",
    "aliasing": "none",
    "mutation": "none",
    "environment": "closed",
    "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
    "platform": sys.platform,
}


def _log(method: str) -> None:
    target = os.environ.get("PYPROVE_MOCK_LOG")
    if target is None or target == "":
        return
    with Path(target).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"method": method, "pid": os.getpid()}, sort_keys=True) + "\n")


def _status_for(obligation: dict[str, Any], options: dict[str, Any]) -> str:
    item_path = str(obligation.get("item_path", ""))
    status_map = options.get("status_map")
    if isinstance(status_map, dict) and item_path in status_map:
        return str(status_map[item_path])
    status = options.get("status")
    if isinstance(status, str):
        return status
    name = item_path.rsplit(".", 1)[-1]
    for token, mapped in (
        ("fail", "failed"),
        ("unsupported", "unsupported"),
        ("unknown", "unknown"),
        ("bounded", "bounded_proved"),
        ("trusted", "trusted"),
        ("runtime", "runtime_only"),
        ("error", "error"),
    ):
        if token in name:
            return mapped
    return "proved"


def _evidence(obligation: dict[str, Any], status: str, options: dict[str, Any]) -> dict[str, Any]:
    evidence: dict[str, Any] = {
        "obligation_id": obligation["obligation_id"],
        "contract_id": obligation.get("contract_id", obligation["obligation_id"]),
        "contract_ids": obligation.get("contract_ids", []),
        "contract_digest": obligation.get("contract_digest", ""),
        "status": status,
        "guarantee_scope": None,
        "bounds": None,
        "assumptions": [],
        "trusted_items": [],
        "diagnostics": [],
        "translation_id": "mock.v2",
    }
    if status == "proved":
        evidence["guarantee_scope"] = PROVED_SCOPE
    elif status == "bounded_proved":
        evidence["guarantee_scope"] = PROVED_SCOPE
        evidence["bounds"] = {"unwind": options.get("unwind", 1)}
    elif status == "trusted":
        evidence["guarantee_scope"] = PROVED_SCOPE
        evidence["assumptions"] = ["mock.trusted"]
        evidence["trusted_items"] = ["mock.item"]
    elif status == "runtime_only":
        evidence["guarantee_scope"] = None
        evidence["diagnostics"] = [{"code": "MOCK-RUNTIME", "message": "mock runtime check only"}]
    elif status == "failed":
        evidence["diagnostics"] = [{"code": "MOCK-FAILED", "message": "mock counterexample x=0"}]
    elif status == "unknown":
        evidence["diagnostics"] = [{"code": "MOCK-UNKNOWN", "message": "mock inconclusive"}]
    elif status == "unsupported":
        evidence["diagnostics"] = [{"code": "MOCK-UNSUPPORTED", "message": "mock unsupported construct"}]
    elif status == "error":
        evidence["diagnostics"] = [{"code": "MOCK-ERROR", "message": "mock infrastructure error"}]
    elif status == "uncontracted":
        evidence["diagnostics"] = [{"code": "MOCK-UNCONTRACTED", "message": "mock uncontracted"}]
    return evidence


def _describe(backend: str, strength: str, solver: str, *, modular: bool) -> dict[str, Any]:
    return {
        "adapter": {"id": "mock", "version": "0.1.0"},
        "backends": [
            {
                "id": backend,
                "version": "0.2.0",
                "proof_strength": strength,
                "solver": {"id": solver, "version": "1.0.0"},
            }
        ],
        "capabilities": {
            "contract_features": sorted(
                {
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
                }
            ),
            "item_kinds": ["function", "method"],
            "v2_features": sorted(
                {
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
                }
            ),
            "proof_strength": {"contract": strength},
            "reports_assumptions": True,
            "reports_trusted_items": True,
            "modular_callee_contracts": modular,
            "translation_id": "mock.v2",
            "supports_fresh": True,
            "no_cheating_mode": {"available": False},
        },
    }


def main(argv: list[str] | None = None) -> int:
    """Serve pyprove-adapter/1 JSON Lines requests on stdin and stdout."""
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--strength", default="unbounded", choices=("unbounded", "bounded", "runtime", "none"))
    parser.add_argument("--backend", default="mock")
    parser.add_argument("--solver", default="mock-solver")
    parser.add_argument("--modular", action="store_true")
    parser.add_argument("--fault", default="")
    parser.add_argument("--sleep", type=float, default=0.0)
    args = parser.parse_args(argv)
    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        method = request.get("method")
        request_id = request.get("id")
        _log(str(method))
        if args.sleep:
            time.sleep(args.sleep)
        if args.fault == "crash":
            return 3
        if args.fault == "malformed":
            sys.stdout.write("this is not json\n")
            sys.stdout.flush()
            continue
        if method == "describe":
            result = _describe(args.backend, args.strength, args.solver, modular=args.modular)
        elif method == "verify":
            params = request.get("params", {})
            options = params.get("options", {}) if isinstance(params, dict) else {}
            obligations = params.get("obligations", []) if isinstance(params, dict) else []
            results = [_evidence(obligation, _status_for(obligation, options), options) for obligation in obligations]
            if args.fault == "missing" and results:
                results = results[:-1]
            if args.fault == "bad_status" and results:
                results[0]["status"] = "verified"
            result = {"results": results}
        else:
            result = {"error": "unknown method"}
        frame: dict[str, Any] = {
            "protocol": PROTOCOL,
            "id": request_id if args.fault != "wrong_id" else (request_id or 0) + 100,
            "result": result,
        }
        sys.stdout.write(json.dumps(frame, sort_keys=True, separators=(",", ":")) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
