# pydbc MCP wrapper

`pydbc-mcp` (or `python -m pydbc.mcp_server`) is an optional thin stdio MCP
server. It exposes three tools:

- `manifest`: runs `pydbc manifest` and returns its JSON output.
- `verify`: runs `pydbc verify` (json/sarif/human) with optional backend,
  `fresh`, `no_cache` and `all` arguments.
- `rules`: runs verification and returns the report's rule diagnostics.

Every tool delegates to the CLI/core and returns a JSON payload containing
`exit_code`, `stdout` and `stderr`. The wrapper contains no proof, status or
backend logic and cannot bypass rules or the strict gate. It is not imported
by `import pydbc`.
