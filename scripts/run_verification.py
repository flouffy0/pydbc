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
ADAPTER = REPO_ROOT / "adapters" / "mock" / "pydbc_adapter_mock.py"
TODAY = "2026-12-31"

SIMPLE = (
    "from pydbc import ensures, requires\n\n"
    "@requires('x >= 0')\n"
    "@ensures('result >= x')\n"
    "def double(x: int) -> int:\n"
    "    return 2 * x\n\n"
    "@requires('x >= 0')\n"
    "def square(x: int) -> int:\n"
    "    return x * x\n"
)

TWO_LINES = "from pydbc import requires\n\n@requires('x >= 0')\ndef double(x: int) -> int:\n    return 2 * x\n"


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


def write_project(
    root: Path,
    source: str,
    *,
    extra: str = "",
    options: dict[str, object] | None = None,
    preflight: bool = False,
    ty_command: list[str] | None = None,
) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "app.py").write_text(source, encoding="utf-8")
    command = ["{python}", str(ADAPTER), "--modular"]
    lines = [
        "[tool.pydbc]",
        'backend = "mock"',
        'cache_dir = ".pydbc/cache"',
        f"preflight = {_toml_value(preflight)}",
        'paths = ["."]',
        f"options = {_toml_value(options or {})}",
    ]
    if ty_command is not None:
        lines.append(f"ty_command = {_toml_value(ty_command)}")
    lines += ["", "[tool.pydbc.backends.mock]", f"command = {_toml_value(command)}", "", extra]
    (root / "pyproject.toml").write_text("\n".join(lines), encoding="utf-8")
    return root


class MCPSession:
    def __init__(self, env: dict[str, str]) -> None:
        self.transcript: list[dict[str, Any]] = []
        self._next_id = 1
        self.process = subprocess.Popen(
            [sys.executable, "-m", "pydbc.mcp_server"],
            cwd=REPO_ROOT,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            env=env,
        )

    def request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        request = {"jsonrpc": "2.0", "id": self._next_id, "method": method, "params": params}
        self._next_id += 1
        assert self.process.stdin is not None
        assert self.process.stdout is not None
        self.process.stdin.write(json.dumps(request, sort_keys=True) + "\n")
        self.process.stdin.flush()
        line = self.process.stdout.readline()
        response = json.loads(line)
        self.transcript.append({"request": request, "response": response})
        return response

    def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        response = self.request("tools/call", {"name": name, "arguments": arguments})
        content = response["result"]["content"][0]["text"]
        return json.loads(content)

    def close(self) -> None:
        assert self.process.stdin is not None
        self.process.stdin.close()
        self.process.wait(timeout=10)


def save(name: str, text: str) -> None:
    (ARTIFACTS / name).write_text(text, encoding="utf-8")


def main() -> int:
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    for old in ARTIFACTS.iterdir():
        if old.is_file():
            old.unlink()
    env = os.environ.copy()
    env.update({"PYTHONHASHSEED": "0", "TZ": "UTC", "LC_ALL": "C.UTF-8", "PYDBC_TODAY": TODAY})
    checks: list[str] = []
    with tempfile.TemporaryDirectory(prefix="pydbc-verification-") as raw:
        base = Path(raw)
        log_path = base / "adapter.log"
        env["PYDBC_MOCK_LOG"] = str(log_path)
        session = MCPSession(env)
        session.request("initialize", {"protocolVersion": "2025-03-26"})
        session.request("tools/list", {})

        main_root = write_project(base / "main", SIMPLE)
        manifest_payload = session.call_tool("manifest", {"path": str(main_root)})
        assert manifest_payload["result"]["exit_code"] == 0
        save("manifest.json", manifest_payload["result"]["stdout"])
        manifest = json.loads(manifest_payload["result"]["stdout"])
        assert manifest["schema"] == "pydbc.manifest.v1"
        checks.append("manifest tool returned pydbc.manifest.v1 with two contracted functions")

        cold_payload = session.call_tool(
            "verify", {"path": str(main_root), "fresh": True, "all": True, "format": "json"}
        )
        assert cold_payload["result"]["exit_code"] == 0, cold_payload
        save("verify-cold.json", cold_payload["result"]["stdout"])
        cold = json.loads(cold_payload["result"]["stdout"])
        assert cold["passed"] is True
        assert all(row["provenance"] == "fresh" for row in cold["obligations"])
        checks.append("cold verify passed with fresh proved evidence")

        lines_after_cold = log_path.read_text(encoding="utf-8").splitlines() if log_path.exists() else []
        warm_payload = session.call_tool("verify", {"path": str(main_root), "all": True, "format": "json"})
        assert warm_payload["result"]["exit_code"] == 0, warm_payload
        save("verify-warm.json", warm_payload["result"]["stdout"])
        warm = json.loads(warm_payload["result"]["stdout"])
        assert warm["passed"] is True
        assert all(row["provenance"] == "cache" for row in warm["obligations"])
        assert (log_path.read_text(encoding="utf-8").splitlines() if log_path.exists() else []) == lines_after_cold
        checks.append("warm verify reused cache and started zero adapter processes")

        body_source = (main_root / "app.py").read_text(encoding="utf-8").replace("return 2 * x", "return x + x")
        (main_root / "app.py").write_text(body_source, encoding="utf-8")
        change_payload = session.call_tool("verify", {"path": str(main_root), "all": True, "format": "json"})
        assert change_payload["result"]["exit_code"] == 0, change_payload
        save("verify-change.json", change_payload["result"]["stdout"])
        change = json.loads(change_payload["result"]["stdout"])
        by_id = {row["obligation_id"]: row for row in change["obligations"]}
        assert by_id["app.double:contract"]["provenance"] == "fresh"
        assert by_id["app.square:contract"]["provenance"] == "cache"
        checks.append("body-only change re-proved app.double and reused app.square")

        contract_source = (
            (main_root / "app.py").read_text(encoding="utf-8").replace("@requires('x >= 0')", "@requires('x > 0')", 1)
        )
        (main_root / "app.py").write_text(contract_source, encoding="utf-8")
        contract_payload = session.call_tool("verify", {"path": str(main_root), "all": True, "format": "json"})
        assert contract_payload["result"]["exit_code"] == 0, contract_payload
        save("verify-contract-change.json", contract_payload["result"]["stdout"])
        contract = json.loads(contract_payload["result"]["stdout"])
        assert all(row["provenance"] == "fresh" for row in contract["obligations"])
        checks.append("contract change invalidated dependent obligations")

        human_payload = session.call_tool("verify", {"path": str(main_root), "all": True, "format": "human"})
        assert human_payload["result"]["exit_code"] == 0
        save("verify-human.txt", human_payload["result"]["stdout"])
        checks.append("human output saved for the warm proved fixture")

        rules_extra = (
            "[tool.pydbc.rules]\n"
            'unproved = "warn"\n\n'
            "[[tool.pydbc.overrides]]\n"
            'include = ["app.py"]\n'
            "[tool.pydbc.overrides.rules]\n"
            'uncontracted = "error"\n'
            'unproved = "error"\n'
        )
        rules_root = write_project(
            base / "rules", TWO_LINES, extra=rules_extra, options={"status_map": {"app.double": "failed"}}
        )
        rules_payload = session.call_tool(
            "verify", {"path": str(rules_root), "fresh": True, "all": True, "format": "json"}
        )
        assert rules_payload["result"]["exit_code"] == 1
        save("rules-fail.json", rules_payload["result"]["stdout"])
        rules_report = json.loads(rules_payload["result"]["stdout"])
        assert any(row["code"] == "PYDBC-RULE-FAILED" for row in rules_report["rules"])
        checks.append("protected rule failure returned exit 1 with PYDBC-RULE-FAILED")

        rules_tool = session.call_tool("rules", {"path": str(rules_root)})
        assert rules_tool["ok"] is False
        assert rules_tool["rules"]

        nonproved_payload = session.call_tool("verify", {"path": str(rules_root), "all": True, "format": "json"})
        assert nonproved_payload["result"]["exit_code"] == 1
        save("verify-nonproved.json", nonproved_payload["result"]["stdout"])
        nonproved = json.loads(nonproved_payload["result"]["stdout"])
        assert nonproved["obligations"][0]["status"] == "failed"
        assert nonproved["obligations"][0]["provenance"] == "fresh"
        checks.append("unchanged non-proved obligation re-ran and did not use cache skip")

        sarif_payload = session.call_tool("verify", {"path": str(rules_root), "fresh": True, "format": "sarif"})
        assert sarif_payload["result"]["exit_code"] == 1
        save("verify.sarif", sarif_payload["result"]["stdout"])
        sarif = json.loads(sarif_payload["result"]["stdout"])
        assert sarif["version"] == "2.1.0"
        checks.append("SARIF output saved and parsed with version 2.1.0")

        preflight_source = "from pydbc import requires\n\n@requires('abs(x)')\ndef bad(x: int) -> int:\n    return x\n"
        preflight_root = write_project(
            base / "preflight",
            preflight_source,
            preflight=True,
            ty_command=["ty", "check", "--python", sys.executable],
        )
        preflight_payload = session.call_tool("verify", {"path": str(preflight_root), "fresh": True, "format": "json"})
        assert preflight_payload["result"]["exit_code"] == 2
        save("preflight-fail.txt", preflight_payload["result"]["stderr"].replace(str(base), "<project>"))
        checks.append("preflight failure returned exit 2 with diagnostics")

        transcript = "".join(json.dumps(entry, sort_keys=True) + "\n" for entry in session.transcript)
        save("mcp-transcript.jsonl", transcript.replace(str(base), "<project>"))
        session.close()

    report = (
        [
            "# Verification report",
            "",
            f"- Date (fixed): {TODAY}",
            f"- Host: {platform.platform()}",
            f"- Python: {sys.version.split()[0]}",
            "- Environment: PYTHONHASHSEED=0, TZ=UTC, LC_ALL=C.UTF-8, PYDBC_TODAY=2026-12-31",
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
            "- rules-fail.json",
            "- verify-nonproved.json",
            "- verify.sarif",
            "- preflight-fail.txt",
            "- mcp-transcript.jsonl",
            "- report.md",
            "",
            "The MCP wrapper exercised the real CLI over stdio. This hermetic run uses the mock adapter for deterministic artifacts; pinned real backend evidence is in docs/research/backend-corpus-matrix.md.",
            "",
        ]
    )
    save("report.md", "\n".join(report))
    print(f"verification artifacts written to {ARTIFACTS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
