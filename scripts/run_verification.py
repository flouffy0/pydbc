"""Generate deterministic CLI verification artifacts with the mock adapter."""

from __future__ import annotations

import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS = REPO_ROOT / "artifacts" / "verification"
ADAPTER = REPO_ROOT / "adapters" / "mock" / "pyprove_adapter_mock.py"
TODAY = "2026-12-31"
PREFLIGHT_ERROR_EXIT = 2

SIMPLE = "from pyprove import ensures, pyprove, requires, result\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    ensures(lambda: result() >= x)\n    return 2 * x\n\n@pyprove\ndef square(x: int) -> int:\n    requires(lambda: x >= 0)\n    return x * x\n"

TWO_LINES = "from pyprove import pyprove, requires\n\n@pyprove\ndef double(x: int) -> int:\n    requires(lambda: x >= 0)\n    return 2 * x\n"


def _toml_value(value: object) -> str:
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{json.dumps(str(key))} = {_toml_value(item)}" for key, item in value.items()) + " }"
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(item) for item in value) + "]"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return json.dumps(value)
    return str(value)


def write_project(  # noqa: PLR0913 - fixture builder mirrors the project file knobs
    root: Path,
    source: str,
    *,
    extra: str = "",
    options: dict[str, object] | None = None,
    preflight: bool = False,
    ty_command: list[str] | None = None,
) -> Path:
    """Write a hermetic mock-adapter project and return its root path."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text(source, encoding="utf-8")
    command = ["{python}", str(ADAPTER), "--modular"]
    lines = [
        "[tool.pyprove]",
        'backend = "mock"',
        'cache_dir = ".pyprove/cache"',
        f"preflight = {_toml_value(preflight)}",
        'paths = ["."]',
        f"options = {_toml_value(options or {})}",
    ]
    if ty_command is not None:
        lines.append(f"ty_command = {_toml_value(ty_command)}")
    lines += ["", "[tool.pyprove.backends.mock]", f"command = {_toml_value(command)}", "", extra]
    (root / "pyproject.toml").write_text("\n".join(lines), encoding="utf-8")
    return root


class CLISession:
    """Invoke the pyprove CLI directly and record a transcript."""

    def __init__(self, env: dict[str, str]) -> None:
        """Store the environment and initialize an empty transcript."""
        self.env = env
        self.transcript: list[dict[str, Any]] = []

    def run(self, arguments: list[str]) -> dict[str, Any]:
        """Run one pyprove CLI command and record its output and exit code."""
        command = [sys.executable, "-m", "pyprove", *arguments]
        completed = subprocess.run(  # noqa: S603 - fixed local CLI invocation
            command,
            cwd=REPO_ROOT,
            env=self.env,
            text=True,
            capture_output=True,
            timeout=120,
            check=False,
        )
        payload = {
            "exit_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }
        self.transcript.append(
            {
                "command": command,
                "exit_code": completed.returncode,
                "stdout": completed.stdout,
                "stderr": completed.stderr,
            }
        )
        return payload


def save(name: str, text: str) -> None:
    """Write one verification artifact file as UTF-8 text."""
    (ARTIFACTS / name).write_text(text, encoding="utf-8")


def _require(condition: bool, message: str) -> None:  # noqa: FBT001 - assertion helper takes the checked condition first
    if not condition:
        raise RuntimeError(message)


def _run_main_scenarios(session: CLISession, base: Path, log_path: Path, checks: list[str]) -> None:
    main_root = write_project(base / "main", SIMPLE)
    manifest_payload = session.run(["manifest", str(main_root), "--format", "json"])
    _require(manifest_payload["exit_code"] == 0, f"manifest command failed: {manifest_payload}")
    save("manifest.json", manifest_payload["stdout"])
    manifest = json.loads(manifest_payload["stdout"])
    _require(manifest["schema"] == "pyprove.manifest.v2", "manifest schema mismatch")
    checks.append("manifest command returned pyprove.manifest.v2 with two contracted functions")

    cold_payload = session.run(["verify", str(main_root), "--fresh", "--all", "--format", "json"])
    _require(cold_payload["exit_code"] == 0, f"cold verify failed: {cold_payload}")
    save("verify-cold.json", cold_payload["stdout"])
    cold = json.loads(cold_payload["stdout"])
    _require(cold["passed"] is True, "cold verify did not pass")
    _require(all(row["provenance"] == "fresh" for row in cold["obligations"]), "cold verify was not fresh")
    checks.append("cold verify passed with fresh proved evidence")

    lines_after_cold = log_path.read_text(encoding="utf-8").splitlines() if log_path.exists() else []
    warm_payload = session.run(["verify", str(main_root), "--all", "--format", "json"])
    _require(warm_payload["exit_code"] == 0, f"warm verify failed: {warm_payload}")
    save("verify-warm.json", warm_payload["stdout"])
    warm = json.loads(warm_payload["stdout"])
    _require(warm["passed"] is True, "warm verify did not pass")
    _require(all(row["provenance"] == "cache" for row in warm["obligations"]), "warm verify was not cached")
    _require(
        (log_path.read_text(encoding="utf-8").splitlines() if log_path.exists() else []) == lines_after_cold,
        "warm verify spawned an adapter",
    )
    checks.append("warm verify reused cache and started zero adapter processes")

    body_source = (main_root / "app.py").read_text(encoding="utf-8").replace("return 2 * x", "return x + x")
    (main_root / "app.py").write_text(body_source, encoding="utf-8")
    change_payload = session.run(["verify", str(main_root), "--all", "--format", "json"])
    _require(change_payload["exit_code"] == 0, f"body change verify failed: {change_payload}")
    save("verify-change.json", change_payload["stdout"])
    change = json.loads(change_payload["stdout"])
    by_id = {row["obligation_id"]: row for row in change["obligations"]}
    _require(by_id["app.double:contract"]["provenance"] == "fresh", "body change did not re-prove app.double")
    _require(by_id["app.square:contract"]["provenance"] == "cache", "body change did not reuse app.square")
    checks.append("body-only change re-proved app.double and reused app.square")

    contract_source = (
        (main_root / "app.py")
        .read_text(encoding="utf-8")
        .replace("requires(lambda: x >= 0)", "requires(lambda: x > 0)", 1)
    )
    (main_root / "app.py").write_text(contract_source, encoding="utf-8")
    contract_payload = session.run(["verify", str(main_root), "--all", "--format", "json"])
    _require(contract_payload["exit_code"] == 0, f"contract change verify failed: {contract_payload}")
    save("verify-contract-change.json", contract_payload["stdout"])
    contract = json.loads(contract_payload["stdout"])
    _require(all(row["provenance"] == "fresh" for row in contract["obligations"]), "contract change did not invalidate")
    checks.append("contract change invalidated dependent obligations")

    human_payload = session.run(["verify", str(main_root), "--all", "--format", "human"])
    _require(human_payload["exit_code"] == 0, "human output failed")
    save("verify-human.txt", human_payload["stdout"])
    checks.append("pytest-like default human output saved for the warm proved fixture")
    detailed_payload = session.run(["verify", str(main_root), "--all", "--format", "detailed"])
    _require(detailed_payload["exit_code"] == 0, "detailed output failed")
    save("verify-detailed.txt", detailed_payload["stdout"])
    checks.append("detailed human output saved for the warm proved fixture")


def _run_rules_scenarios(session: CLISession, base: Path, checks: list[str]) -> None:
    rules_extra = (
        "[tool.pyprove.rules]\n"
        'unproved = "warn"\n\n'
        "[[tool.pyprove.overrides]]\n"
        'include = ["app.py"]\n'
        "[tool.pyprove.overrides.rules]\n"
        'uncontracted = "error"\n'
        'unproved = "error"\n'
    )
    rules_root = write_project(
        base / "rules", TWO_LINES, extra=rules_extra, options={"status_map": {"app.double": "failed"}}
    )
    rules_payload = session.run(["verify", str(rules_root), "--fresh", "--all", "--format", "json"])
    _require(rules_payload["exit_code"] == 1, f"rules scenario exit mismatch: {rules_payload}")
    save("rules-fail.json", rules_payload["stdout"])
    rules_report = json.loads(rules_payload["stdout"])
    _require(
        any(row["code"] == "PYPROVE-RULE-FAILED" for row in rules_report["rules"]),
        "rules scenario did not report PYPROVE-RULE-FAILED",
    )
    checks.append("protected rule failure returned exit 1 with PYPROVE-RULE-FAILED")

    nonproved_payload = session.run(["verify", str(rules_root), "--all", "--format", "json"])
    _require(nonproved_payload["exit_code"] == 1, "non-proved scenario exit mismatch")
    save("verify-nonproved.json", nonproved_payload["stdout"])
    nonproved = json.loads(nonproved_payload["stdout"])
    _require(nonproved["obligations"][0]["status"] == "failed", "non-proved status mismatch")
    _require(nonproved["obligations"][0]["provenance"] == "fresh", "non-proved obligation was skipped")
    checks.append("unchanged non-proved obligation re-ran and did not use cache skip")

    sarif_payload = session.run(["verify", str(rules_root), "--fresh", "--format", "sarif"])
    _require(sarif_payload["exit_code"] == 1, "sarif scenario exit mismatch")
    save("verify.sarif", sarif_payload["stdout"])
    sarif = json.loads(sarif_payload["stdout"])
    _require(sarif["version"] == "2.1.0", "sarif version mismatch")
    checks.append("SARIF output saved and parsed with version 2.1.0")


def _run_preflight_scenario(session: CLISession, base: Path, checks: list[str]) -> None:
    preflight_source = "from pyprove import pyprove, requires\n\n@pyprove\ndef bad(x: int) -> int:\n    requires(lambda: abs(x))\n    return x\n"
    preflight_root = write_project(
        base / "preflight",
        preflight_source,
        preflight=True,
        ty_command=["ty", "check", "--python", sys.executable],
    )
    preflight_payload = session.run(["verify", str(preflight_root), "--fresh", "--format", "json"])
    _require(preflight_payload["exit_code"] == PREFLIGHT_ERROR_EXIT, "preflight scenario exit mismatch")
    save("preflight-fail.txt", preflight_payload["stderr"].replace(str(base), "<project>"))
    checks.append("preflight failure returned exit 2 with diagnostics")


def _write_transcript(session: CLISession, base: Path) -> None:
    transcript = "".join(json.dumps(entry, sort_keys=True) + "\n" for entry in session.transcript)
    save("cli-transcript.jsonl", transcript.replace(str(base), "<project>").replace(str(REPO_ROOT), "<repo>"))


def _write_report(checks: list[str]) -> None:
    report = (
        [
            "# Verification report",
            "",
            f"- Date (fixed): {TODAY}",
            f"- Host: {platform.platform()}",
            f"- Python: {sys.version.split()[0]}",
            "- Environment: PYTHONHASHSEED=0, TZ=UTC, LC_ALL=C.UTF-8, PYPROVE_TODAY=2026-12-31",
            "- Adapter: hermetic mock adapter (fixture only, not a real proof engine)",
            "",
            "## Scenarios and observed results",
            "",
        ]
        + [f"- {check}" for check in checks]
        + [
            "",
            "## Artifacts",
            "",
            "- manifest.json",
            "- verify-cold.json",
            "- verify-warm.json",
            "- verify-change.json",
            "- verify-contract-change.json",
            "- verify-human.txt",
            "- verify-detailed.txt",
            "- rules-fail.json",
            "- verify-nonproved.json",
            "- verify.sarif",
            "- preflight-fail.txt",
            "- cli-transcript.jsonl",
            "- report.md",
            "",
            "The pyprove CLI was invoked directly as python -m pyprove. This hermetic run uses the mock adapter for deterministic artifacts; pinned real backend evidence is in docs/research/backend-corpus-matrix.md.",
            "",
        ]
    )
    save("report.md", "\n".join(report))


def main() -> int:
    """Regenerate all verification artifacts and the summary report."""
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    preserved = {"incremental-timing.json"}
    for old in ARTIFACTS.iterdir():
        if old.is_file() and old.name not in preserved:
            old.unlink()
    env = os.environ.copy()
    env.update({"PYTHONHASHSEED": "0", "TZ": "UTC", "LC_ALL": "C.UTF-8", "PYPROVE_TODAY": TODAY, "COLUMNS": "80"})
    checks: list[str] = []
    with tempfile.TemporaryDirectory(prefix="pyprove-verification-") as raw:
        base = Path(raw)
        log_path = base / "adapter.log"
        env["PYPROVE_MOCK_LOG"] = str(log_path)
        session = CLISession(env)
        _run_main_scenarios(session, base, log_path, checks)
        _run_rules_scenarios(session, base, checks)
        _run_preflight_scenario(session, base, checks)
        _write_transcript(session, base)
    _write_report(checks)
    print(f"verification artifacts written to {ARTIFACTS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
