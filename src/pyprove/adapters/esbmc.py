"""ESBMC-Python adapter: bounded evidence only, never an unbounded proof."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from pyprove.adapters._harness import HarnessError, build_harness, missing_features, old_expr_used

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
    }
)
CONTRACT_FEATURES = [
    "connectives",
    "ensures",
    "iff",
    "implies",
    "let",
    "old",
    "requires",
    "result",
    "typed",
    "typed_literals",
]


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
            "contract_features": CONTRACT_FEATURES,
            "item_kinds": ["function"],
            "proof_strength": {"contract": "bounded"},
            "reports_assumptions": True,
            "reports_trusted_items": True,
            "modular_callee_contracts": False,
            "translation_id": "esbmc-python.harness.v2",
            "supports_fresh": True,
            "v2_features": sorted(SUPPORTED_FEATURES),
            "no_cheating_mode": {"available": False},
        },
    }


def _evidence(
    obligation: dict[str, Any],
    status: str,
    diagnostic: dict[str, Any] | None = None,
    bounds: dict[str, Any] | None = None,
    *,
    unbounded_ir: bool = True,
) -> dict[str, Any]:
    scope = None
    if status in {"bounded_proved", "failed"}:
        scope = {
            "termination": "unknown",
            "exceptions": "unknown",
            "integers": "ir_overapprox" if unbounded_ir else "bounded64",
            "floats": "ir_ieee_enclosure" if unbounded_ir else "unknown",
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
        "translation_id": "esbmc-python.harness.v2",
    }


def _verify_one(obligation: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:  # noqa: C901, PLR0911, PLR0912 - fail-closed adapter stage dispatch
    options = params.get("options", {}) if isinstance(params.get("options"), dict) else {}
    command = options.get("esbmc_command", ["esbmc"])
    if not isinstance(command, list) or not all(isinstance(item, str) for item in command):
        return _evidence(
            obligation, "error", {"code": "ESBMC-CONFIG", "message": "esbmc_command must be a list of strings"}
        )
    root = Path(str(params.get("project_root", ".")))
    command = [item.replace("{python}", sys.executable).replace("{root}", str(root)) for item in command]
    function_name = str(obligation.get("item_path", "")).rsplit(".", 1)[-1]
    unwind = options.get("unwind", 1)
    if not isinstance(unwind, int) or isinstance(unwind, bool) or unwind < 0:
        return _evidence(
            obligation, "error", {"code": "ESBMC-CONFIG", "message": "unwind must be a non-negative integer"}
        )
    missing = missing_features(obligation, SUPPORTED_FEATURES)
    if missing:
        return _evidence(
            obligation,
            "unsupported",
            diagnostic={
                "code": "ESBMC-CAPABILITY",
                "message": "unsupported v2 feature(s): " + ", ".join(missing),
            },
        )
    if old_expr_used(obligation):
        return _evidence(
            obligation,
            "unsupported",
            diagnostic={
                "code": "ESBMC-CAPABILITY-OLD-EXPR",
                "message": "old(EXPR) on non-parameter expressions is excluded from this harness subset",
            },
        )
    try:
        harness, info = build_harness(obligation, root, mode="esbmc")
    except HarnessError as exc:
        return _evidence(obligation, "unsupported", {"code": "ESBMC-TRANSLATE", "message": str(exc)})
    if not info.ensures:
        return _evidence(
            obligation, "unknown", {"code": "ESBMC-NO-POSTCONDITION", "message": "no ensures clause to check"}
        )
    run_dir = Path(str(params.get("run_dir", tempfile.gettempdir())))
    run_dir.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="esbmc-", dir=run_dir))
    target = scratch / "harness.py"
    target.write_text(harness, encoding="utf-8")
    unbounded_ir = bool(options.get("esbmc_ir", True))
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
        "--python",
        sys.executable,
    ]
    if unbounded_ir:
        args += ["--ir", "--ir-ieee"]
    timeout_ms = params.get("timeout_ms", 300_000)
    timeout_seconds = float(timeout_ms) / 1000.0 if isinstance(timeout_ms, (int, float)) else 300.0
    try:
        completed = subprocess.run(  # noqa: S603 - backend command is explicit project configuration
            args, cwd=root, text=True, capture_output=True, timeout=timeout_seconds, check=False
        )
    except FileNotFoundError:
        return _evidence(obligation, "error", {"code": "ESBMC-MISSING", "message": f"{command[0]!r} was not found"})
    except subprocess.TimeoutExpired:
        return _evidence(
            obligation, "unknown", {"code": "ESBMC-TIMEOUT", "message": "esbmc timed out"}, bounds={"unwind": unwind}
        )
    except OSError as exc:
        return _evidence(obligation, "error", {"code": "ESBMC-ERROR", "message": str(exc)})
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    output = (completed.stdout or "") + (completed.stderr or "")
    output = output.replace(str(scratch), "<harness>")
    if completed.returncode == 0 and "VERIFICATION SUCCESSFUL" in output:
        return _evidence(
            obligation,
            "bounded_proved",
            bounds={"unwind": unwind, "integer_ir": unbounded_ir},
            unbounded_ir=unbounded_ir,
        )
    if completed.returncode == 1 or "VERIFICATION FAILED" in output or "Violated property" in output:
        return _evidence(
            obligation,
            "failed",
            {"code": "ESBMC-COUNTEREXAMPLE", "message": output.strip()[:2000] or "esbmc reported a violated property"},
            bounds={"unwind": unwind, "integer_ir": unbounded_ir},
            unbounded_ir=unbounded_ir,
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
