"""Touchstone adapter: unbounded proved evidence for the loop-free scalar fragment."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from pyprove.adapters._harness import HarnessError, StructuralInfo, build_harness, missing_features, old_expr_used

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
        "adapter": {"id": "touchstone", "version": "0.1.0"},
        "backends": [
            {
                "id": "touchstone",
                "version": "touchstone-harness",
                "proof_strength": "unbounded",
                "solver": {"id": "z3+cvc5", "version": "python-packages"},
            }
        ],
        "capabilities": {
            "contract_features": CONTRACT_FEATURES,
            "item_kinds": ["function"],
            "proof_strength": {"contract": "unbounded"},
            "reports_assumptions": True,
            "reports_trusted_items": True,
            "modular_callee_contracts": False,
            "translation_id": "touchstone-harness.v2",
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
        "translation_id": "touchstone-harness.v2",
    }


def _scope(info: StructuralInfo) -> dict[str, str]:
    return {
        "termination": "proved" if info.structurally_total else "unknown",
        "exceptions": "modeled",
        "integers": "exact",
        "floats": "ieee754" if info.has_float else "none",
        "aliasing": "none",
        "mutation": "none",
        "environment": "closed" if not info.has_imports else "unknown",
        "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
        "platform": sys.platform,
    }


def _parse_json(stdout: str) -> dict[str, Any] | None:
    text = stdout.strip()
    if not text:
        return None
    start = text.find("{")
    if start < 0:
        return None
    try:
        parsed = json.loads(text[start:])
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _verify_one(obligation: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:  # noqa: C901, PLR0911, PLR0912 - fail-closed adapter stage dispatch
    options = params.get("options", {}) if isinstance(params.get("options"), dict) else {}
    command = options.get("touchstone_command", ["touchstone"])
    if not isinstance(command, list) or not all(isinstance(item, str) for item in command):
        return _evidence(
            obligation,
            "error",
            diagnostic={"code": "TOUCHSTONE-CONFIG", "message": "touchstone_command must be a list of strings"},
        )
    root = Path(str(params.get("project_root", ".")))
    command = [item.replace("{python}", sys.executable).replace("{root}", str(root)) for item in command]
    function_name = str(obligation.get("item_path", "")).rsplit(".", 1)[-1]
    missing = missing_features(obligation, SUPPORTED_FEATURES)
    if missing:
        return _evidence(
            obligation,
            "unsupported",
            diagnostic={
                "code": "TOUCHSTONE-CAPABILITY",
                "message": "unsupported v2 feature(s): " + ", ".join(missing),
            },
        )
    if old_expr_used(obligation):
        return _evidence(
            obligation,
            "unsupported",
            diagnostic={
                "code": "TOUCHSTONE-CAPABILITY-OLD-EXPR",
                "message": "old(EXPR) on non-parameter expressions is excluded from this harness subset",
            },
        )
    try:
        harness, info = build_harness(obligation, root, mode="touchstone")
    except HarnessError as exc:
        return _evidence(obligation, "unsupported", diagnostic={"code": "TOUCHSTONE-TRANSLATE", "message": str(exc)})
    if not info.ensures:
        return _evidence(
            obligation,
            "unknown",
            diagnostic={"code": "TOUCHSTONE-NO-POSTCONDITION", "message": "no ensures clause to prove"},
        )
    if info.has_string:
        return _evidence(
            obligation,
            "unsupported",
            diagnostic={
                "code": "TOUCHSTONE-STRING",
                "message": "string encoding is excluded from the Touchstone proved subset",
            },
        )
    run_dir = Path(str(params.get("run_dir", tempfile.gettempdir())))
    run_dir.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="touchstone-", dir=run_dir))
    target = scratch / "harness.py"
    target.write_text(harness, encoding="utf-8")
    timeout_ms = options.get("touchstone_timeout_ms", 60_000)
    if not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool) or timeout_ms <= 0:
        shutil.rmtree(scratch, ignore_errors=True)
        return _evidence(
            obligation,
            "error",
            diagnostic={"code": "TOUCHSTONE-CONFIG", "message": "touchstone_timeout_ms must be a positive integer"},
        )
    args = [*command, "verify", str(target), "--func", function_name, "--json", "--timeout", str(timeout_ms)]
    budget = options.get("budget")
    if isinstance(budget, str):
        args += ["--budget", budget]
    try:
        completed = subprocess.run(  # noqa: S603 - backend command is explicit project configuration
            args, cwd=root, text=True, capture_output=True, timeout=(timeout_ms / 1000.0) + 30.0, check=False
        )
    except FileNotFoundError:
        return _evidence(
            obligation, "error", diagnostic={"code": "TOUCHSTONE-MISSING", "message": f"{command[0]!r} was not found"}
        )
    except subprocess.TimeoutExpired:
        return _evidence(
            obligation, "unknown", diagnostic={"code": "TOUCHSTONE-TIMEOUT", "message": "touchstone timed out"}
        )
    except OSError as exc:
        return _evidence(obligation, "error", diagnostic={"code": "TOUCHSTONE-ERROR", "message": str(exc)})
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    parsed = _parse_json(completed.stdout or "")
    if parsed is None:
        output = ((completed.stdout or "") + (completed.stderr or "")).replace(str(scratch), "<harness>").strip()
        return _evidence(
            obligation,
            "error" if completed.returncode not in {0, 1, 2} else "unknown",
            diagnostic={
                "code": "TOUCHSTONE-OUTPUT",
                "message": output[:2000] or f"touchstone exited with {completed.returncode}",
            },
        )
    verdict = str(parsed.get("status", "")).upper()
    scope = _scope(info)
    if verdict == "PROVED":
        if not info.structurally_total:
            return _evidence(
                obligation,
                "unknown",
                scope=scope,
                diagnostic={
                    "code": "TOUCHSTONE-TERMINATION",
                    "message": "postcondition proved but structural termination is not established",
                },
            )
        if info.has_imports:
            return _evidence(
                obligation,
                "unknown",
                scope=scope,
                diagnostic={
                    "code": "TOUCHSTONE-SCOPE",
                    "message": "external imports leave the environment scope incomplete",
                },
            )
        return _evidence(obligation, "proved", scope=scope)
    if verdict == "REFUTED":
        message = str(
            parsed.get("counterexample")
            or parsed.get("reason")
            or parsed.get("trace")
            or "touchstone refuted the contract"
        )
        return _evidence(
            obligation, "failed", scope=scope, diagnostic={"code": "TOUCHSTONE-REFUTED", "message": message[:2000]}
        )
    if verdict == "UNKNOWN":
        message = str(parsed.get("reason") or "touchstone returned UNKNOWN")
        return _evidence(
            obligation, "unknown", scope=scope, diagnostic={"code": "TOUCHSTONE-UNKNOWN", "message": message[:2000]}
        )
    return _evidence(
        obligation,
        "unsupported",
        scope=scope,
        diagnostic={"code": "TOUCHSTONE-UNSUPPORTED", "message": json.dumps(parsed, sort_keys=True)[:2000]},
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
