# Tutorial: first proof and first falsification

This tutorial walks through one real proof with Touchstone and one falsification
run with CrossHair. It assumes the repository checkout and `uv sync --locked`
from the [README](../README.md). Setup commands may download pinned tools into
isolated environments; `pyprove` itself never installs backends on import or
verify.

## Prerequisites

- Python 3.12 or newer and `uv`.
- A Unix-like shell for `uv` and the development scripts shown here.
- Network access the first time `pyprove setup` installs an isolated backend.

Run from the repository root:

```sh
uv sync --locked
```

## First real proof: examples/kernel

`examples/kernel` contains one typed function with `requires` and `ensures`
body clauses. Install and configure the pinned Touchstone 1.62.0 backend in
its isolated `uv tool` environment:

```sh
uv run pyprove setup examples/kernel --backend touchstone
```

`pyprove setup` verifies the installed version and writes a managed
`[tool.pyprove]` configuration into the example's `pyproject.toml`. Now
verify it with the strict proved gate:

```sh
uv run pyprove verify examples/kernel --fresh --require proved --all
```

The expected result is exit code 0 and a session ending in `1 proved`.
`pyprove` extracts the v2 manifest with CPython's AST, runs the typed
preflight gate, checks the obligation's required `v2_features` against the
Touchstone adapter descriptor, runs the external adapter, and accepts only
complete unbounded `proved` evidence.

Useful variations:

- `--format json` or `--format sarif` produce deterministic, color-free
  evidence for tools.
- `--no-preflight` skips the configured `ty`/`ruff` gate for hermetic
  experiments.
- `--no-cache` disables cache reads and writes; `--fresh` skips reads but
  still writes fresh proved entries.

If the backend is missing or the configuration is invalid, verification exits
2 with a diagnostic; it never turns an infrastructure failure into `proved`.
See [backends.md](backends.md) for setup details and measured scope.

## First falsification: examples/falsify

The falsification example uses a typed list/string shape outside the narrow
Touchstone/Nagini proved fragment. Configure CrossHair with the falsify
profile:

```sh
uv run pyprove setup examples/falsify --profile falsify
uv run pyprove verify examples/falsify --fresh --require no-counterexample --all
```

If your checkout does not yet expose named setup profiles, `--backend
crosshair` configures the same CrossHair backend.

`--require no-counterexample` is an explicit falsification-friendly gate. A
clean CrossHair run reports `no_counterexample`, which means only that no
counterexample was found within what it explored:

- `no_counterexample` is **not a proof** and is never rendered or serialized
  as `proved`.
- `no_counterexample` never satisfies the strict `--require proved` gate and
  is never cached.
- A violated contract reports `failed` with a diagnostic witness and makes the
  command exit 1. Fix the implementation or contract and rerun.

The gate exits 0 only when every selected obligation is `proved` or
`no_counterexample` and rules pass; `failed` and `error` still fail. See
[statuses.md](statuses.md) and [cli.md](cli.md) for the complete status and
gate semantics, and [backends.md](backends.md) for the measured limits of
falsification and proof backends.

## Next steps

- Task recipes for CI, backends, cache and conformance fixtures:
  [how-to.md](how-to.md).
- Complete documentation index: [reference.md](reference.md).
- Grammar and capability split: [grammar.md](grammar.md) and
  [contracts.md](contracts.md).
- Measured backend scope and evidence: [backends.md](backends.md) and
  [v2-coverage.md](v2-coverage.md).
