# Verification through MCP

`scripts/run_verification.py` copies a hermetic fixture project to a temporary
directory, starts `python -m pydbc.mcp_server` with a fixed environment
(`PYTHONHASHSEED=0`, `TZ=UTC`, `LC_ALL=C.UTF-8`, `PYDBC_TODAY=2026-12-31`),
and exercises the real CLI through the MCP `manifest`, `verify` and `rules`
tools. It saves artifacts under `artifacts/verification/`:

- `manifest.json`, `verify-cold.json`, `verify-warm.json`,
  `verify-change.json`, `verify-contract-change.json`;
- `rules-fail.json`, `verify-nonproved.json`, `preflight-fail.txt`;
- `verify-human.txt`, `verify.sarif`, `mcp-transcript.jsonl`,
  `report.md`.

Run:

```sh
uv run python scripts/run_verification.py
```

The script asserts exit codes, statuses, provenance (cache vs fresh), zero
adapter starts on warm proved runs, expected misses after changes, rule failure
exit 1 and preflight failure exit 2. It uses the hermetic mock adapter, not a
real proof backend.
