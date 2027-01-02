"""CrossHair adapter: falsification only, never a proof backend."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from pyprove.adapters._harness import HarnessError, build_harness, missing_features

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
        "adapter": {"id": "crosshair", "version": "0.1.0"},
        "backends": [
            {
                "id": "crosshair",
                "version": "crosshair-external",
                "proof_strength": "none",
                "solver": {"id": "z3", "version": "unknown"},
            }
        ],
        "capabilities": {
            "contract_features": CONTRACT_FEATURES,
            "item_kinds": ["function"],
            "proof_strength": {"contract": "none"},
            "reports_assumptions": False,
            "reports_trusted_items": False,
            "modular_callee_contracts": False,
            "translation_id": "crosshair-assert.v2",
            "supports_fresh": True,
            "v2_features": sorted(SUPPORTED_FEATURES),
            "no_cheating_mode": {"available": False},
        },
    }


def _evidence(obligation: dict[str, Any], status: str, diagnostic: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "obligation_id": obligation["obligation_id"],
        "contract_id": obligation.get("contract_id", obligation["obligation_id"]),
        "contract_ids": obligation.get("contract_ids", []),
        "contract_digest": obligation.get("contract_digest", ""),
        "status": status,
        "guarantee_scope": None,
        "bounds": None,
        "assumptions": [],
        "trusted_items": [],
        "diagnostics": [] if diagnostic is None else [diagnostic],
        "translation_id": "crosshair-assert.v2",
    }


def _verify_one(obligation: dict[str, Any], params: dict[str, Any]) -> dict[str, Any]:  # noqa: PLR0911 - fail-closed adapter stage dispatch
    options = params.get("options", {}) if isinstance(params.get("options"), dict) else {}
    command = options.get("crosshair_command", ["crosshair", "check"])
    if not isinstance(command, list) or not all(isinstance(item, str) for item in command):
        return _evidence(
            obligation, "error", {"code": "CROSSHAIR-CONFIG", "message": "crosshair_command must be a list of strings"}
        )
    root = Path(str(params.get("project_root", ".")))
    command = [item.replace("{python}", sys.executable).replace("{root}", str(root)) for item in command]
    timeout_ms = params.get("timeout_ms", 60_000)
    timeout_seconds = float(timeout_ms) / 1000.0 if isinstance(timeout_ms, (int, float)) else 60.0
    missing = missing_features(obligation, SUPPORTED_FEATURES)
    if missing:
        return _evidence(
            obligation,
            "unsupported",
            diagnostic={
                "code": "CROSSHAIR-CAPABILITY",
                "message": "unsupported v2 feature(s): " + ", ".join(missing),
            },
        )
    try:
        harness, info = build_harness(obligation, root, mode="crosshair")
    except HarnessError as exc:
        return _evidence(obligation, "unsupported", {"code": "CROSSHAIR-TRANSLATE", "message": str(exc)})
    if not info.ensures:
        return _evidence(
            obligation, "unknown", {"code": "CROSSHAIR-NO-POSTCONDITION", "message": "no ensures clause to falsify"}
        )
    run_dir = Path(str(params.get("run_dir", tempfile.gettempdir())))
    run_dir.mkdir(parents=True, exist_ok=True)
    scratch = Path(tempfile.mkdtemp(prefix="crosshair-", dir=run_dir))
    target = scratch / "harness.py"
    target.write_text(harness, encoding="utf-8")
    try:
        completed = subprocess.run(  # noqa: S603 - backend command is explicit project configuration
            [*command, "--analysis_kind=asserts", str(target)],
            cwd=root,
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
    except FileNotFoundError:
        return _evidence(obligation, "error", {"code": "CROSSHAIR-MISSING", "message": f"{command[0]!r} was not found"})
    except subprocess.TimeoutExpired:
        return _evidence(obligation, "unknown", {"code": "CROSSHAIR-TIMEOUT", "message": "crosshair timed out"})
    except OSError as exc:
        return _evidence(obligation, "error", {"code": "CROSSHAIR-ERROR", "message": str(exc)})
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    output = (completed.stdout or completed.stderr or "").strip()
    output = output.replace(str(scratch), "<harness>")
    if completed.returncode == 0:
        return _evidence(
            obligation,
            "no_counterexample",
            {
                "code": "CROSSHAIR-NO-COUNTEREXAMPLE",
                "message": "no counterexample found; absence of one is not a proof",
            },
        )
    if completed.returncode == 1:
        return _evidence(
            obligation,
            "failed",
            {"code": "CROSSHAIR-COUNTEREXAMPLE", "message": output[:2000] or "crosshair found a counterexample"},
        )
    return _evidence(
        obligation,
        "unsupported",
        {"code": "CROSSHAIR-UNSUPPORTED", "message": output[:2000] or f"crosshair exited with {completed.returncode}"},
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
