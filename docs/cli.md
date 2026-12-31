# Command-line interface

```text
pydbc manifest [PATH] [--format json|human] [--output FILE] [--config FILE]
pydbc verify [PATH] [OPTIONS]
pydbc diff [PATH] --base MANIFEST [--approvals FILE] [--format json|human] [--output FILE]
pydbc retirement validate FILE [--format json|human] [--output FILE]
```

## verify options

- `--backend ID`: select a configured backend (overrides `PYDBC_BACKEND` and `[tool.pydbc].backend`).
- `--fresh`: bypass cache reads and re-prove all selected obligations; still writes fresh results.
- `--no-cache`: disable cache reads and writes.
- `--cache-dir PATH`: override the cache directory.
- `--timeout-ms MS`: adapter timeout.
- `--option KEY=VALUE`: adapter option; repeatable; values parse as JSON scalars otherwise stay strings.
- `--require proved`: explicit strict gate (the only accepted value).
- `--all`: include `proved` obligations in the output.
- `--format human|json|sarif`: output format (default `human`).
- `--diagnostics summary|full`: accepted for CLI compatibility; diagnostics are preserved in JSON and SARIF.
- `--output FILE`: write the result to a file and leave stdout empty.
- `--function ITEM_PATH`: limit scope to an exact item path such as `app.double`; repeatable.
- `--no-preflight`: skip the configured `ty`/`ruff` gate (useful for hermetic tests only).
- `--today YYYY-MM-DD`: fix the date used for baseline expiry (also `PYDBC_TODAY`).

stdout carries only the selected result format; progress, warnings and errors go
to stderr. JSON is deterministic, sorted, timestamp-free and contains no ANSI
escapes. Human output uses the default `unsatisfied` view.

## Configuration

```toml
[tool.pydbc]
backend = "mock"
cache_dir = ".pydbc/cache"
timeout_ms = 300000
paths = ["src"]
preflight = true
ty_command = ["ty", "check"]
ruff_command = ["ruff", "check"]
baseline = ".pydbc-baseline.json"       # optional
approvals = ".pydbc-approvals.json"     # optional

[tool.pydbc.options]
solver = "z3"

[tool.pydbc.backends.mock]
command = ["{python}", "adapters/mock/pydbc_adapter_mock.py"]
timeout_ms = 5000

[tool.pydbc.backends.mock.options]
mode = "proved"

[tool.pydbc.rules]
unproved = "warn"

[[tool.pydbc.overrides]]
include = ["src/app.py"]
[tool.pydbc.overrides.rules]
uncontracted = "error"
unproved = "error"
```

Precedence is CLI flags > allowlisted environment (`PYDBC_BACKEND`,
`PYDBC_CACHE_DIR`, `PYDBC_TIMEOUT_MS`) > `[tool.pydbc]` > defaults. A
configured backend not declared in `[tool.pydbc.backends]` exits 2 with the
available backend names. Commands expand `{python}` to the current interpreter
and `{root}` to the project root.
