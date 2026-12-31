from __future__ import annotations

import contextlib
import io
import json
import sys
from typing import Any

from pydbc import __version__
from pydbc.cli import main as cli_main

_TOOLS: list[dict[str, Any]] = [
    {
        "name": "manifest",
        "description": "Extract the pydbc manifest without importing or executing user code.",
        "inputSchema": {"type": "object", "properties": {"path": {"type": "string", "default": "."}}},
    },
    {
        "name": "verify",
        "description": "Run preflight, rules, cache-aware adapter verification and gate evaluation.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "default": "."},
                "backend": {"type": "string"},
                "fresh": {"type": "boolean", "default": False},
                "no_cache": {"type": "boolean", "default": False},
                "all": {"type": "boolean", "default": False},
                "format": {"type": "string", "enum": ["json", "sarif", "human"], "default": "json"},
            },
        },
    },
    {
        "name": "rules",
        "description": "Run verification and return rule diagnostics from the report.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "default": "."},
                "backend": {"type": "string"},
            },
        },
    },
]


def _capture_cli(arguments: list[str]) -> dict[str, Any]:
    stdout = io.StringIO()
    stderr = io.StringIO()
    with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = cli_main(arguments)
    return {"exit_code": code, "stdout": stdout.getvalue(), "stderr": stderr.getvalue()}


def call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if name == "manifest":
        path = str(arguments.get("path", "."))
        result = _capture_cli(["manifest", path, "--format", "json"])
        return {"ok": result["exit_code"] == 0, "result": result}
    if name == "verify":
        args = ["verify", str(arguments.get("path", ".")), "--format", str(arguments.get("format", "json"))]
        if arguments.get("backend"):
            args += ["--backend", str(arguments["backend"])]
        if arguments.get("fresh"):
            args.append("--fresh")
        if arguments.get("no_cache"):
            args.append("--no-cache")
        if arguments.get("all"):
            args.append("--all")
        result = _capture_cli(args)
        return {"ok": result["exit_code"] == 0, "result": result}
    if name == "rules":
        args = ["verify", str(arguments.get("path", ".")), "--format", "json"]
        if arguments.get("backend"):
            args += ["--backend", str(arguments["backend"])]
        result = _capture_cli(args)
        parsed = None
        if result["stdout"].strip():
            try:
                parsed = json.loads(result["stdout"])
            except json.JSONDecodeError:
                parsed = None
        rules = parsed.get("rules", []) if isinstance(parsed, dict) else []
        return {"ok": result["exit_code"] == 0, "result": result, "rules": rules}
    raise ValueError(f"unknown tool: {name}")


def handle_message(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    request_id = message.get("id")
    if request_id is None:
        return None
    if method == "initialize":
        params = message.get("params", {})
        protocol_version = params.get("protocolVersion", "2025-03-26") if isinstance(params, dict) else "2025-03-26"
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "protocolVersion": protocol_version,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "pydbc", "version": __version__},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": request_id, "result": {"tools": _TOOLS}}
    if method == "tools/call":
        params = message.get("params", {})
        if not isinstance(params, dict) or not isinstance(params.get("name"), str):
            return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32602, "message": "tools/call needs name"}}
        arguments = params.get("arguments", {})
        if not isinstance(arguments, dict):
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "error": {"code": -32602, "message": "arguments must be an object"},
            }
        try:
            payload = call_tool(params["name"], arguments)
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": request_id,
                "result": {"content": [{"type": "text", "text": json.dumps({"error": str(exc)})}], "isError": True},
            }
        return {
            "jsonrpc": "2.0",
            "id": request_id,
            "result": {
                "content": [{"type": "text", "text": json.dumps(payload, sort_keys=True)}],
                "isError": not bool(payload.get("ok", False)),
            },
        }
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": -32601, "message": f"unknown method: {method}"}}


def serve(stream: Any = None) -> int:
    source = sys.stdin if stream is None else stream
    for line in source:
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}
        else:
            if not isinstance(message, dict):
                response = {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
            else:
                response = handle_message(message)
        if response is not None:
            sys.stdout.write(json.dumps(response, sort_keys=True, separators=(",", ":")) + "\n")
            sys.stdout.flush()
    return 0


def main() -> None:
    raise SystemExit(serve())


if __name__ == "__main__":
    main()
