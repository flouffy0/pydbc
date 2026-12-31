from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from tests.conftest import write_project

from pydbc.mcp_server import handle_message

SOURCE = "from pydbc import requires\n\n@requires('x >= 0')\ndef double(x: int) -> int:\n    return 2 * x\n"


def test_initialize_and_tools_list_contract() -> None:
    init = handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}
    )
    assert init is not None
    assert init["result"]["serverInfo"]["name"] == "pydbc"
    listed = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert listed is not None
    names = {tool["name"] for tool in listed["result"]["tools"]}
    assert names == {"manifest", "verify", "rules"}
    assert handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_tools_call_manifest_verify_and_rules(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    manifest = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "manifest", "arguments": {"path": str(root)}},
        }
    )
    assert manifest is not None
    assert manifest["result"]["isError"] is False
    payload = json.loads(manifest["result"]["content"][0]["text"])
    assert payload["result"]["exit_code"] == 0
    verified = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "verify", "arguments": {"path": str(root), "fresh": True, "format": "json"}},
        }
    )
    assert verified is not None
    assert verified["result"]["isError"] is False
    rules = handle_message(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "rules", "arguments": {"path": str(root)}},
        }
    )
    assert rules is not None
    assert json.loads(rules["result"]["content"][0]["text"])["ok"] is True


def test_mcp_stdio_server_transcript(tmp_path: Path) -> None:
    root = write_project(tmp_path, SOURCE)
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "verify", "arguments": {"path": str(root), "fresh": True, "format": "json"}},
        },
    ]
    completed = subprocess.run(
        [sys.executable, "-m", "pydbc.mcp_server"],
        input="".join(json.dumps(request) + "\n" for request in requests),
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
    responses = [json.loads(line) for line in completed.stdout.splitlines()]
    assert responses[0]["id"] == 1
    assert responses[1]["id"] == 2
    assert responses[1]["result"]["isError"] is False
