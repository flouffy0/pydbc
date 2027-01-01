# Verification through the CLI

`scripts/run_verification.py` copies a hermetic fixture project to a temporary
directory, invokes `python -m pyprove` directly with a fixed environment
(`PYTHONHASHSEED=0`, `TZ=UTC`, `LC_ALL=C.UTF-8`, `PYPROVE_TODAY=2026-12-31`),
and exercises the `manifest` and `verify` commands. It saves artifacts under
`artifacts/verification/`:

- `manifest.json`, `verify-cold.json`, `verify-warm.json`,
  `verify-change.json`, `verify-contract-change.json`;
- `rules-fail.json`, `verify-nonproved.json`, `preflight-fail.txt`;
- `verify-human.txt` (pytest-like default human report),
  `verify-detailed.txt` (detailed human report), `verify.sarif`,
  `cli-transcript.jsonl`, `report.md`.

Run:

```sh
uv run python scripts/run_verification.py
```

The script asserts exit codes, statuses, provenance (cache vs fresh), zero
adapter starts on warm proved runs, expected misses after changes, rule failure
exit 1 and preflight failure exit 2. It uses the hermetic mock adapter, not a
real proof backend. It preserves the separate non-hermetic
`incremental-timing.json` artifact instead of regenerating it.

## Measured incremental example

`scripts/run_incremental_timing.py` is a non-hermetic development script for
`examples/incremental`. It removes the example cache, runs the cold
`--fresh` command and the warm cached command with the pinned Nagini 1.3.1
development backend, measures wall time with external bash `time`
(`TIMEFORMAT=%R`) and asserts both runs pass, cold output is fresh with cache
misses, warm output is cached with zero adapter spawns, and no ANSI escapes
appear. It writes `artifacts/verification/incremental-timing.json` with the
date, host, Python, backend/adapter/solver versions, fixed environment,
commands and actual outputs. Wall-clock timings are host-dependent and are
never placed in deterministic reports or JSON/SARIF artifacts; the README
measured numbers and outputs match that artifact. The hermetic gate does not
run Nagini or regenerate the timing artifact.
