# Command-line interface

```text
pyprove manifest [PATH] [--format json|human] [--output FILE] [--config FILE]
pyprove verify [PATH] [OPTIONS]
pyprove diff [PATH] --base MANIFEST [--approvals FILE] [--format json|human] [--output FILE]
pyprove retirement validate FILE [--format json|human] [--output FILE]
```

## verify options

- `--backend ID`: select a configured backend (overrides `PYPROVE_BACKEND` and
  `[tool.pyprove].backend`). Repeat the option to select an ordered candidate
  list, for example `--backend primary --backend secondary`; candidates run
  and aggregate as described in [statuses.md](statuses.md).
- `--max-parallel N`: maximum number of concurrent adapter work groups
  (positive integer, default `4`); overrides `[tool.pyprove].max_parallel`.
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
- `--today YYYY-MM-DD`: fix the date used for baseline expiry (also `PYPROVE_TODAY`).

stdout carries only the selected result format; progress, warnings and errors go
to stderr. JSON is deterministic, sorted, timestamp-free and contains no ANSI
escapes. Human output uses the default `unsatisfied` view.

## Configuration

```toml
[tool.pyprove]
backend = "mock"            # or an ordered candidate list: ["primary", "secondary"]
max_parallel = 4
cache_dir = ".pyprove/cache"
timeout_ms = 300000
paths = ["src"]
preflight = true
ty_command = ["ty", "check"]
ruff_command = ["ruff", "check"]
baseline = ".pyprove-baseline.json"       # optional
approvals = ".pyprove-approvals.json"     # optional

[tool.pyprove.options]
solver = "z3"

[tool.pyprove.backends.mock]
command = ["pyprove-adapter-mock"]
timeout_ms = 5000

[tool.pyprove.backends.mock.options]
mode = "proved"

[tool.pyprove.rules]
unproved = "warn"

[[tool.pyprove.overrides]]
include = ["src/app.py"]
[tool.pyprove.overrides.rules]
uncontracted = "error"
unproved = "error"
```

Precedence is CLI flags > allowlisted environment (`PYPROVE_BACKEND`,
`PYPROVE_CACHE_DIR`, `PYPROVE_TIMEOUT_MS`) > `[tool.pyprove]` > defaults.
`PYPROVE_BACKEND` selects one backend; the `@pyprove` decorator can
override candidates per target with `backend="id"` or
`backends=("a", "b")` (not both). An unknown, empty or duplicate backend
name exits 2 with the available backend names. Commands expand `{python}` to the current interpreter
and `{root}` to the project root.
