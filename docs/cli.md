# Command-line interface

```text
pyprove [PATH] [VERIFY OPTIONS]
pyprove manifest [PATH] [--format json|human] [--output FILE] [--config FILE]
pyprove verify [PATH] [OPTIONS]
pyprove diff [PATH] --base MANIFEST [--approvals FILE] [--format json|human] [--output FILE]
pyprove retirement validate FILE [--format json|human] [--output FILE]
pyprove setup [PATH] [--backend ID | --profile NAME] [--check]
pyprove init [PATH]
pyprove doctor [PATH] [--format json|human]
pyprove cache clear [PATH] [--format human|json]
```

## Default command and formats

Running `pyprove` with no subcommand is equivalent to `pyprove verify . --all`:
it verifies every contracted target under the configured paths with the
complete obligation view. `pyprove [PATH]` and verify options without a
subcommand (for example `pyprove examples/demo --fresh`) use the same
default. Explicit `manifest`, `verify`, `diff` and `retirement`
subcommands, top-level `--help`/`--version`, and exit codes remain
unchanged (`0` pass, `1` failed or zero obligations, `2` usage/config/
extraction/preflight).

`--format human` (default) is a pytest-like session report:

- header `proof session starts`, platform/Python/pyprove line, `collected N
  obligations`;
- deterministic per-file progress lines with one symbol per obligation and a
  cumulative percentage: `.` proved, `F` failed, `E` error, `s`
  unsupported, `?` unknown, `b` bounded_proved, `r` runtime_only, `t`
  trusted, `u` uncontracted;
- `cache: hits=... fresh=... adapter_spawns=...` line;
- `FAILURES` blocks for non-proved obligations with status, item path,
  provenance, source location, canonical clauses, diagnostics/witness/details,
  attempts, conflict summary and actionable hints;
- `RULES`, `PREFLIGHT` and `EXTRACTION` sections when diagnostics exist;
- `short proof summary info` lines and a final nonzero status count line.

The pytest-like human view always lists all selected obligations and never
contains wall-clock durations. It honors 40/80/120-column width wrapping and
the `--color auto|always|never` policy (8 basic ANSI colors; symbols and words
remain readable without color). `--format detailed` renders the previous
detailed human report with the `PASS`/`FAIL` header, gate/cache summary and
per-obligation blocks; `--format json` and `--format sarif` remain
deterministic, timestamp-free and color-free. `--all` controls proved rows
for `detailed`, `json` and `sarif`; defaulted `pyprove [...]` invocations
use the complete view, while explicit `pyprove verify` keeps the
`unsatisfied` default for those formats.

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
- `--require proved|no-counterexample`: gate mode (default `proved`). `proved` is the strict gate: only complete `proved` evidence passes, so `no_counterexample` evidence fails. `no-counterexample` is the explicit falsification-friendly mode: it accepts `proved` and `no_counterexample` evidence; `no_counterexample` remains non-proved evidence, is never rendered or serialized as `proved`, and never satisfies the strict `proved` gate. Unknown values are rejected with exit code `2`.
- `--all`: include `proved` obligations in detailed/JSON/SARIF output (pytest-like human always shows all obligations).
- `--format human|detailed|json|sarif`: output format (default `human` pytest-like; `detailed` is the previous detailed human report).
- `--color auto|always|never`: human output color policy (default `auto`, TTY-gated, honoring `NO_COLOR` and `FORCE_COLOR`; `NO_COLOR` wins). JSON and SARIF are always color-free.
- `--diagnostics summary|full`: accepted for CLI compatibility; diagnostics are preserved in JSON and SARIF.
- `--output FILE`: write the result to a file and leave stdout empty.
- `--function ITEM_PATH`: limit scope to an exact item path such as `app.double`; repeatable.
- `--no-preflight`: skip the configured `ty`/`ruff` gate (useful for hermetic tests only).
- `--today YYYY-MM-DD`: fix the date used for baseline expiry (also `PYPROVE_TODAY`).

stdout carries only the selected result format; progress, warnings and errors go
to stderr. JSON is deterministic, sorted, timestamp-free and contains no ANSI
escapes. Default `human` output always shows the full pytest-like session;
`detailed`, `json` and `sarif` use the `unsatisfied` view for explicit `verify`
unless `--all` is passed, while defaulted `pyprove [...]` uses the complete
view.

## Gate modes, exit codes and examples

The gate mode is selected explicitly with `--require`. The default is
`--require proved`.

- `--require proved`: exit code `0` only when at least one obligation is
  selected and every selected obligation has complete `proved` evidence and
  rules pass. `no_counterexample`, `bounded_proved`, `trusted`,
  `runtime_only`, `unknown`, `unsupported`, `uncontracted`, `failed` and
  `error` fail the gate.
- `--require no-counterexample`: exit code `0` only when at least one
  obligation is selected and every selected obligation is `proved` or
  `no_counterexample`, and rules pass. `failed` and `error` fail the gate,
  and `unknown`, `unsupported`, `bounded_proved`, `trusted`,
  `runtime_only` and `uncontracted` never pass.

Both modes use the same exit codes:

- `0`: the selected gate mode passes and rules pass.
- `1`: the gate fails (including zero selected obligations) or a rule fails.
- `2`: usage, configuration, extraction or preflight failure, including an
  unknown `--require` value.

`no_counterexample` is not a proof and non-proved evidence is never cached.
See [statuses.md](statuses.md) for the full status and precedence rules.

Strict proved gate example:

```sh
pyprove verify . --fresh --require proved --all
```

Explicit falsification gate example:

```sh
pyprove verify . --fresh --require no-counterexample --all
```

## Verify scope, cache and tests

`pyprove verify` checks every contracted target under the configured
`paths` (all scanned files by default) unless exact `--function ITEM_PATH`
filters narrow the selected set. An empty selected set fails the strict
`proved` gate. `--fresh` skips cache reads and re-proves, but still writes
fresh valid cache entries; `--no-cache` disables both cache reads and cache
writes. Cache hits are a local iteration optimization, not portable proof
certificates.

pyprove never generates, updates, deletes or rewrites test files. The
`retirement validate` command only validates an explicit retirement record;
verification checks contracts and reports evidence without editing tests.

Multi-backend selection uses named backend identifiers only: a single
`backend` string or an ordered `backend = ["a", "b"]` list, repeated
`--backend` options and target `@pyprove(backends=("a", "b"))`. Numeric slot
tables such as `[tool.pyprove.backends.0]` are rejected; digits are ordinary
named ids only if an adapter descriptor advertises them, with no implicit
numeric ordering or 0..9 cap.

## init

`pyprove init [PATH]` creates a minimal zero-dependency project at `PATH`
(default `.`): a `pyproject.toml` with `[project]` name/version and a
comment pointing to `pyprove setup`, plus `app.py` with one `@pyprove`
function using `requires` and `ensures` body clauses. It writes no backend
or dependency configuration and prints the next `pyprove setup` and
`pyprove verify` commands. If `PATH` is not empty or already contains a
project, it exits `2` with `PYPROVE-INIT-EXISTS` without overwriting files.

## doctor

`pyprove doctor [PATH]` checks that the project configuration loads, the
selected backend is declared by its adapter, the expanded adapter command
answers the `pyprove-adapter/1` describe frame within the configured timeout
with a valid descriptor, and an existing cache directory is writable. It does
not extract contracts, run proof obligations, install tools or use the network.

Human output prints one line per check after a `doctor: healthy` or
`doctor: unhealthy` header. `--format json` emits deterministic, sorted JSON
with the `pyprove.doctor.v1` schema. Exit code `0` means every check passed,
`1` means at least one check failed (for example a missing executable or an
invalid adapter frame), and `2` reports a configuration or usage error.

## setup

`pyprove setup` is the entry point for configuring an isolated proof backend.
It installs pinned backend tools through `uv` and writes one managed
`[tool.pyprove]` block without touching an existing unmanaged table.

`--backend ID` configures one backend (`touchstone`, `crosshair` or
`nagini`). `--profile NAME` selects a documented bundle:

- `proved`: `touchstone`
- `falsify`: `crosshair`
- `loops`: `nagini`
- `all`: `touchstone`, `nagini` and `crosshair`, with the backend list
  configured in that order

The `--backend` and `--profile` options are mutually exclusive, `PATH`
defaults to `.`, and `--check` limits the command to validation. Validation
errors exit `2` with stable codes: `PYPROVE-SETUP-BACKEND` for an unknown
backend, `PYPROVE-SETUP-ARGS` for conflicting or unknown profile arguments
and `PYPROVE-SETUP-CONFIG` for an existing configuration that
`pyprove setup` does not manage.

## cache clear

`pyprove cache clear [PATH] [--format human|json]` removes the configured
project cache directory without starting a backend or using the network.
`PATH` defaults to `.`. The command loads the project configuration,
resolves `cache_dir`, and refuses a cache directory that resolves outside the
project root, resolves to the project root, contains a symbolic link or is not
a directory; refusal exits `2` with `PYPROVE-CACHE-SAFE` and removes nothing.
Otherwise it removes the directory tree when present and prints the removed
path and file count, exiting `0` even when the cache is absent.
`--format json` emits deterministic JSON with `cache_dir`, `removed_files`
and `existed`.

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
name exits 2 with the available backend names. Backend keys are named
identifiers: `[tool.pyprove] backend = ["a", "b"]` with
`[tool.pyprove.backends.<id>]` tables is the only multi-backend syntax;
numeric slot tables and implicit 0..9 ordering are rejected. Commands expand
`{python}` to the current interpreter and `{root}` to the project root.
