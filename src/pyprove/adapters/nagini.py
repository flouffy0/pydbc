"""Nagini adapter: proved evidence for a deliberately narrow pure scalar subset."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from pyprove.adapters._harness import HarnessError, StructuralInfo, build_harness, missing_features

PROTOCOL = "pyprove-adapter/1"

SUPPORTED_FEATURES = frozenset(
    {
        "requires",
        "ensures",
        "result",
        "old",
        "typed_literals",
        "let",
        "connectives",
        "pure",
        "predicate",
        "quantifiers",
        "type_domain_quantifiers",
        "loops",
        "loop_invariants",
        "invariant",
    }
)
CONTRACT_FEATURES = [
    "connectives",
    "ensures",
    "exists",
    "forall",
    "iff",
    "implies",
    "invariants",
    "let",
    "loops",
    "old",
    "quantifiers",
    "requires",
    "result",
    "typed",
    "typed_literals",
]


def _describe() -> dict[str, Any]:
    return {
        "adapter": {"id": "nagini", "version": "0.1.0"},
        "backends": [
            {
                "id": "nagini",
                "version": "nagini-1.3.1",
                "proof_strength": "unbounded",
                "solver": {"id": "viper-silicon", "version": "nagini-1.3.1"},
            }
        ],
        "capabilities": {
            "contract_features": CONTRACT_FEATURES,
            "item_kinds": ["function"],
            "proof_strength": {"contract": "unbounded"},
            "reports_assumptions": True,
            "reports_trusted_items": True,
            "modular_callee_contracts": False,
            "translation_id": "nagini-harness.v2",
            "supports_fresh": True,
            "v2_features": sorted(SUPPORTED_FEATURES),
            "no_cheating_mode": {"available": False},
        },
    }


def _evidence(
    obligation: dict[str, Any],
    status: str,
    *,
    scope: dict[str, str] | None = None,
    diagnostic: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "obligation_id": obligation["obligation_id"],
        "contract_id": obligation.get("contract_id", obligation["obligation_id"]),
        "contract_ids": obligation.get("contract_ids", []),
        "contract_digest": obligation.get("contract_digest", ""),
        "status": status,
        "guarantee_scope": scope,
        "bounds": None,
        "assumptions": [],
        "trusted_items": [],
        "diagnostics": [] if diagnostic is None else [diagnostic],
        "translation_id": "nagini-harness.v2",
    }


def _scope(info: StructuralInfo) -> dict[str, str]:
    modeled = info.has_methods or info.has_classes or "field_access" in info.features
    return {
        "termination": "proved",
        "exceptions": "none",
        "integers": "exact",
        "floats": "none",
        "aliasing": "modeled" if modeled else "none",
        "mutation": "modeled" if modeled else "none",
        "environment": "closed",
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "platform": sys.platform,
    }


def _verify_one(obligation: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:  # noqa: C901, PLR0911, PLR0912 - fail-closed adapter stage dispatch
    options = params.get("options", {}) if isinstance(params.get("options"), dict) else {}
    command = options.get("nagini_command", ["nagini"])
    if not isinstance(command, list) or not all(isinstance(item, str) for item in command):
        return _evidence(
            obligation,
            "error",
            diagnostic={"code": "NAGINI-CONFIG", "message": "nagini_command must be a list of strings"},
        )
    root = Path(str(params.get("project_root", ".")))
    command = [item.replace("{python}", sys.executable).replace("{root}", str(root)) for item in command]
    verifier = options.get("verifier", "silicon")
    if verifier not in {"silicon", "carbon"}:
        return _evidence(
            obligation, "error", diagnostic={"code": "NAGINI-CONFIG", "message": "verifier must be silicon or carbon"}
        )
    missing = missing_features(obligation, SUPPORTED_FEATURES)
    if missing:
        return _evidence(
            obligation,
            "unsupported",
            diagnostic={
                "code": "NAGINI-CAPABILITY",
                "message": "unsupported v2 feature(s): " + ", ".join(missing),
            },
        )
    try:
        harness, info = build_harness(obligation, root, mode="nagini")
    except HarnessError as exc:
        return _evidence(obligation, "unsupported", diagnostic={"code": "NAGINI-TRANSLATE", "message": str(exc)})
    if not info.ensures:
        return _evidence(
            obligation,
            "unknown",
            diagnostic={"code": "NAGINI-NO-POSTCONDITION", "message": "no ensures clause to prove"},
        )
    if info.nagini_unsafe_arithmetic:
        return _evidence(
            obligation,
            "unsupported",
            diagnostic={
                "code": "NAGINI-ARITHMETIC",
                "message": (
                    "division/modulo requires a nonzero integer literal divisor or an int parameter "
                    "proven strictly positive by a requires(...) precondition and never rebound; true division and "
                    "other divisors are excluded from the Nagini proved subset"
                ),
            },
        )
    if info.has_float:
        return _evidence(
            obligation,
            "unsupported",
            diagnostic={"code": "NAGINI-FLOAT", "message": "float encoding is excluded from the Nagini proved subset"},
        )
    if info.has_string:
        return _evidence(
            obligation,
            "unsupported",
            diagnostic={
                "code": "NAGINI-STRING",
                "message": "string encoding is excluded from the Nagini proved subset",
            },
        )
    if info.nagini_unsafe_min_max:
        return _evidence(
            obligation,
            "unsupported",
            diagnostic={
                "code": "NAGINI-BUILTIN",
                "message": "min/max requires at least two integer-valued arguments in the Nagini proved subset",
            },
        )
    if info.has_imports:
        return _evidence(
            obligation,
            "unknown",
            diagnostic={
                "code": "NAGINI-ENVIRONMENT",
                "message": "external imports leave the environment scope incomplete",
            },
        )
    if not info.structurally_total:
        return _evidence(
            obligation,
            "unknown",
            diagnostic={"code": "NAGINI-TERMINATION", "message": "structural termination is not established"},
        )
    run_dir = Path(str(params.get("run_dir", tempfile.gettempdir())))
    run_dir.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="nagini-", dir=run_dir))
    target = scratch / "harness.py"
    target.write_text(harness, encoding="utf-8")
    timeout_ms = options.get("nagini_timeout_ms", 120_000)
    if not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool) or timeout_ms <= 0:
        shutil.rmtree(scratch, ignore_errors=True)
        return _evidence(
            obligation,
            "error",
            diagnostic={"code": "NAGINI-CONFIG", "message": "nagini_timeout_ms must be a positive integer"},
        )
    try:
        completed = subprocess.run(  # noqa: S603 - backend command is explicit project configuration
            [*command, "--verifier", verifier, str(target)],
            cwd=root,
            text=True,
            capture_output=True,
            timeout=(timeout_ms / 1000.0) + 30.0,
            check=False,
        )
    except FileNotFoundError:
        return _evidence(
            obligation, "error", diagnostic={"code": "NAGINI-MISSING", "message": f"{command[0]!r} was not found"}
        )
    except subprocess.TimeoutExpired:
        return _evidence(obligation, "unknown", diagnostic={"code": "NAGINI-TIMEOUT", "message": "nagini timed out"})
    except OSError as exc:
        return _evidence(obligation, "error", diagnostic={"code": "NAGINI-ERROR", "message": str(exc)})
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    output = ((completed.stdout or "") + (completed.stderr or "")).replace(str(scratch), "<harness>")
    if completed.returncode == 0 and "Verification successful" in output:
        return _evidence(obligation, "proved", scope=_scope(info))
    if "Verification failed" in output or completed.returncode == 1:
        return _evidence(
            obligation,
            "failed",
            scope=_scope(info),
            diagnostic={
                "code": "NAGINI-FAILED",
                "message": output.strip()[:2000] or "nagini did not verify the contract",
            },
        )
    if "Postcondition might not hold" in output or "might not hold" in output:
        return _evidence(
            obligation,
            "failed",
            scope=_scope(info),
            diagnostic={"code": "NAGINI-FAILED", "message": output.strip()[:2000]},
        )
    return _evidence(
        obligation,
        "unsupported",
        diagnostic={
            "code": "NAGINI-UNSUPPORTED",
            "message": output.strip()[:2000] or f"nagini exited with {completed.returncode}",
        },
    )


def main() -> int:
    """Serve pyprove-adapter/1 JSON Lines requests on stdin and stdout."""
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
