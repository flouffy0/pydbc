#!/usr/bin/env python3
"""ESBMC-Python adapter: bounded evidence only, never an unbounded proof."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

PROTOCOL = "pydbc-adapter/1"


def _describe() -> dict[str, Any]:
    return {
        "adapter": {"id": "esbmc", "version": "0.1.0"},
        "backends": [
            {
                "id": "esbmc",
                "version": "esbmc-external",
                "proof_strength": "bounded",
                "solver": {"id": "esbmc-internal", "version": "unknown"},
            }
        ],
        "capabilities": {
            "contract_features": ["requires", "ensures"],
            "item_kinds": ["function"],
            "proof_strength": {"contract": "bounded"},
            "reports_assumptions": True,
            "reports_trusted_items": True,
            "modular_callee_contracts": False,
            "translation_id": "esbmc-python.external.v1",
            "supports_fresh": True,
            "no_cheating_mode": {"available": False},
        },
    }


def _evidence(
    obligation: dict[str, Any],
    status: str,
    diagnostic: dict[str, Any] | None = None,
    bounds: dict[str, Any] | None = None,
) -> dict[str, Any]:
    scope = None
    if status in {"bounded_proved", "failed"}:
        scope = {
            "termination": "unknown",
            "exceptions": "unknown",
            "integers": "bounded64",
            "floats": "unknown",
            "aliasing": "unknown",
            "mutation": "unknown",
            "environment": "unknown",
            "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "platform": sys.platform,
        }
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
        "diagnostics": [] if diagnostic is None else [diagnostic],
        "translation_id": "esbmc-python.external.v1",
    }


def _verify_one(obligation: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:
    options = params.get("options", {}) if isinstance(params.get("options"), dict) else {}
    command = options.get("esbmc_command", ["esbmc"])
    if not isinstance(command, list) or not all(isinstance(item, str) for item in command):
        return _evidence(
            obligation, "error", {"code": "ESBMC-CONFIG", "message": "esbmc_command must be a list of strings"}
        )
    source = obligation.get("source", {})
    root = Path(str(params.get("project_root", ".")))
    command = [item.replace("{python}", sys.executable).replace("{root}", str(root)) for item in command]
    target = root / str(source.get("file", ""))
    function_name = str(obligation.get("item_path", "")).rsplit(".", 1)[-1]
    unwind = options.get("unwind", 1)
    if not isinstance(unwind, int) or isinstance(unwind, bool) or unwind < 0:
        return _evidence(
            obligation, "error", {"code": "ESBMC-CONFIG", "message": "unwind must be a non-negative integer"}
        )
    args = [
        *command,
        str(target),
        "--function",
        function_name,
        "--enforce-contract",
        function_name,
        "--unwind",
        str(unwind),
        "--multi-property",
    ]
    timeout_ms = params.get("timeout_ms", 300_000)
    timeout_seconds = float(timeout_ms) / 1000.0 if isinstance(timeout_ms, (int, float)) else 300.0
    try:
        completed = subprocess.run(args, cwd=root, text=True, capture_output=True, timeout=timeout_seconds, check=False)
    except FileNotFoundError:
        return _evidence(obligation, "error", {"code": "ESBMC-MISSING", "message": f"{command[0]!r} was not found"})
    except subprocess.TimeoutExpired:
        return _evidence(
            obligation, "unknown", {"code": "ESBMC-TIMEOUT", "message": "esbmc timed out"}, bounds={"unwind": unwind}
        )
    except OSError as exc:
        return _evidence(obligation, "error", {"code": "ESBMC-ERROR", "message": str(exc)})
    output = (completed.stdout or "") + (completed.stderr or "")
    if completed.returncode == 0 and "VERIFICATION SUCCESSFUL" in output:
        return _evidence(obligation, "bounded_proved", bounds={"unwind": unwind})
    if completed.returncode == 1 or "VERIFICATION FAILED" in output or "Violated property" in output:
        return _evidence(
            obligation,
            "failed",
            {"code": "ESBMC-COUNTEREXAMPLE", "message": output.strip()[:2000] or "esbmc reported a violated property"},
            bounds={"unwind": unwind},
        )
    if completed.returncode == 0:
        return _evidence(
            obligation,
            "unknown",
            {"code": "ESBMC-NO-VERDICT", "message": "esbmc exited without a recognized verdict"},
            bounds={"unwind": unwind},
        )
    return _evidence(
        obligation,
        "unsupported",
        {"code": "ESBMC-UNSUPPORTED", "message": output.strip()[:2000] or f"esbmc exited with {completed.returncode}"},
        bounds={"unwind": unwind},
    )


def main() -> int:
    for line in sys.stdin:
        if not line.strip():
            continue
        request = json.loads(line)
        method = request.get("method")
        if method == "describe":
            result: dict[str, Any] = _describe()
        elif method == "verify":
            params = request.get("params", {})
            obligations = params.get("obligations", []) if isinstance(params, dict) else []
            result = {"results": [_verify_one(obligation, params) for obligation in obligations]}
        else:
            result = {"error": "unknown method"}
        frame = {"protocol": PROTOCOL, "id": request["id"], "result": result}
        sys.stdout.write(json.dumps(frame, sort_keys=True, separators=(",", ":")) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
