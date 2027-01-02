# How-to guides

Practical recipes for common pyprove tasks. For a first walkthrough see
[tutorial.md](tutorial.md); for the full documentation map see
[reference.md](reference.md).

## Run pyprove in CI

Use the published composite GitHub Action after `actions/checkout`. It sets up
uv and Python, installs pyprove, runs `pyprove verify` with the selected gate
mode, and fails on a non-zero exit:

```yaml
name: pyprove
on:
  pull_request:
permissions:
  contents: read
jobs:
  verify:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - id: pyprove
        uses: flouffy0/pyprove@<commit-sha>
        with:
          path: .
          require: proved
          # backend: touchstone
          # sarif-path: pyprove.sarif
          # args: "--all --color never"
```

For the falsification gate set `require: no-counterexample` and usually
`backend: crosshair`. Upload SARIF with a code-scanning workflow when you want
annotations; API, action inputs, pre-commit hook ids and repository workflows
are documented in [ci.md](ci.md) and [sarif.md](sarif.md). Pre-commit users
can run the proved or falsify hook with
`pre-commit run pyprove --all-files` or
`pre-commit run pyprove-falsify --all-files`.

## Configure a backend

`pyprove setup` is the entry point for isolated backend installation:

```sh
uv run pyprove setup . --backend touchstone
uv run pyprove setup . --backend crosshair
uv run pyprove setup . --backend nagini
```

Check configuration and adapter health without running proof obligations:

```sh
uv run pyprove doctor .
uv run pyprove adapter check .
```

For multiple candidates, configure named backends in `pyproject.toml` and
select them in order with repeated `--backend` flags or a list:

```toml
[tool.pyprove]
backend = ["fast", "thorough"]
max_parallel = 2

[tool.pyprove.backends.fast]
command = ["/opt/adapters/fast-adapter"]

[tool.pyprove.backends.thorough]
command = ["/opt/adapters/thorough-adapter"]
```

Numeric slot tables such as `[tool.pyprove.backends.0]` are rejected.
Capability gates, fail-closed aggregation and measured backend scope are in
[backends.md](backends.md); the protocol is in
[adapter-protocol.md](adapter-protocol.md).

## Use the cache and measure incremental proof

`examples/incremental` contains two Nagini-provable targets. `counting.py`
combines a finite `for` loop invariant, `let`, `typed` and result clauses:

```python
from pyprove import ensures, invariant, let, pyprove, requires, result, typed


@pyprove
def sum_first(n: int) -> int:
    requires(lambda: n >= 0)
    ensures(lambda: result() >= typed(0, int))
    ensures(lambda: let(0, int, lambda zero: result() >= zero))
    total = 0
    for _ in range(n):
        invariant(lambda: total >= 0)
        total += 1
    return total
```

`ranges.py` combines a finite `forall`/`implies` quantifier with `old`,
`result` and `typed`:

```python
from pyprove import ensures, forall, implies, old, pyprove, requires, result, typed


@pyprove
def increment(x: int) -> int:
    requires(lambda: x >= 0)
    requires(lambda: x <= 100)
    requires(lambda: forall(range(x), lambda i: implies(i >= 0, typed(i + 1, int) > 0)))
    ensures(lambda: result() > old(x))
    ensures(lambda: result() == old(x) + typed(1, int))
    return x + 1
```

Nagini 1.3.1 is required for this measurement (development setup:
`scripts/install-dev-backends.sh`; see [backends.md](backends.md)).
The example uses `pyprove-adapter-nagini` from the local `uv` environment and
the repository cache directory `.pyprove/cache`. Strings and termination
variants are outside the Nagini proved subset, so the example has no string
literals and uses finite `for range(...)` loops where no variant is needed.
`--format detailed` is recorded below so per-obligation provenance is visible;
the default `human` format prints the pytest-like session report with the same
cache and spawn counters.

Cold run (cache reads skipped, fresh evidence written) and warm run (cache
reused):

```sh
time uv run --frozen pyprove verify examples/incremental --fresh --all --format detailed
time uv run --frozen pyprove verify examples/incremental --all --format detailed
```

Recorded on 2027-01-01 on Linux-7.3.11-arch1-2-x86_64-with-glibc2.44 with Python 3.13.13
and backend nagini (version nagini-1.3.1,
viper-silicon), measured with external bash `time`
(`TIMEFORMAT=%R`): cold 24.28 s, warm
0.13 s. Wall-clock timings are host-dependent;
deterministic JSON and human reports contain cache and spawn counters without
wall-clock values. See `artifacts/verification/incremental-timing.json` and
`scripts/run_incremental_timing.py` for the recorded artifact and measurement
script.

Cold output (`provenance: fresh`, `cache: hits=0
fresh=2 adapter_spawns=2`):

```text
pyprove verify [PASS]
gate: require=proved passed=passed total=2 unsatisfied=0
counts: proved=2 bounded_proved=0 runtime_only=0 trusted=0 uncontracted=0
        failed=0 unknown=0 unsupported=0 error=0
cache: hits=0 fresh=2 adapter_spawns=2
obligations: 2 shown of 2
obligation: counting.sum_first:contract
  status: proved
  item: counting.sum_first
  provenance: fresh
  location: counting.py:5:1
  clauses:
    requires counting.sum_first:requires:0 at counting.py:6:5: n >= 0
    ensures counting.sum_first:ensures:0 at counting.py:7:5: result() >=
      typed(0, int)
    ensures counting.sum_first:ensures:1 at counting.py:8:5: let(0, int, lambda
      zero: result() >= zero)
    invariant[loop=0] counting.sum_first:invariant:0 at counting.py:11:9: total
      >= 0
  attempts:
    [1] backend=nagini status=proved provenance=fresh version=nagini-1.3.1
      solver=viper-silicon@nagini-1.3.1
obligation: ranges.increment:contract
  status: proved
  item: ranges.increment
  provenance: fresh
  location: ranges.py:5:1
  clauses:
    requires ranges.increment:requires:0 at ranges.py:6:5: x >= 0
    requires ranges.increment:requires:1 at ranges.py:7:5: x <= 100
    requires ranges.increment:requires:2 at ranges.py:8:5: forall(range(x),
      lambda i: implies(i >= 0, typed(i + 1, int) > 0))
    ensures ranges.increment:ensures:0 at ranges.py:9:5: result() > old(x)
    ensures ranges.increment:ensures:1 at ranges.py:10:5: result() == old(x) +
      typed(1, int)
  attempts:
    [1] backend=nagini status=proved provenance=fresh version=nagini-1.3.1
      solver=viper-silicon@nagini-1.3.1
rules: ok
preflight: not run
```

Warm output (`provenance: cache`, `cache: hits=2
fresh=0 adapter_spawns=0`):

```text
pyprove verify [PASS]
gate: require=proved passed=passed total=2 unsatisfied=0
counts: proved=2 bounded_proved=0 runtime_only=0 trusted=0 uncontracted=0
        failed=0 unknown=0 unsupported=0 error=0
cache: hits=2 fresh=0 adapter_spawns=0
obligations: 2 shown of 2
obligation: counting.sum_first:contract
  status: proved
  item: counting.sum_first
  provenance: cache
  location: counting.py:5:1
  clauses:
    requires counting.sum_first:requires:0 at counting.py:6:5: n >= 0
    ensures counting.sum_first:ensures:0 at counting.py:7:5: result() >=
      typed(0, int)
    ensures counting.sum_first:ensures:1 at counting.py:8:5: let(0, int, lambda
      zero: result() >= zero)
    invariant[loop=0] counting.sum_first:invariant:0 at counting.py:11:9: total
      >= 0
  attempts:
    [1] backend=nagini status=proved provenance=cache version=nagini-1.3.1
      solver=viper-silicon@nagini-1.3.1
obligation: ranges.increment:contract
  status: proved
  item: ranges.increment
  provenance: cache
  location: ranges.py:5:1
  clauses:
    requires ranges.increment:requires:0 at ranges.py:6:5: x >= 0
    requires ranges.increment:requires:1 at ranges.py:7:5: x <= 100
    requires ranges.increment:requires:2 at ranges.py:8:5: forall(range(x),
      lambda i: implies(i >= 0, typed(i + 1, int) > 0))
    ensures ranges.increment:ensures:0 at ranges.py:9:5: result() > old(x)
    ensures ranges.increment:ensures:1 at ranges.py:10:5: result() == old(x) +
      typed(1, int)
  attempts:
    [1] backend=nagini status=proved provenance=cache version=nagini-1.3.1
      solver=viper-silicon@nagini-1.3.1
rules: ok
preflight: not run
```

## Run conformance fixtures

Conformance fixtures exercise syntax, protocol and report plumbing; they are
not proof showcases. `examples/struct_return` uses the mock fixture to cover
structs, loops, variants and quantifiers, and `examples/multi-backend` shows
ordered candidate attempts:

```sh
uv run pyprove verify examples/multi-backend --fresh --require proved --all
```

The corpus runner validates the protocol and classification contract in
isolated temporary projects. The hermetic stub pipeline needs no real backend:

```sh
uv run python scripts/run_backend_corpus.py --stub --output artifacts/backend-corpus/stub.json
```

With pinned development backends installed by
`scripts/install-dev-backends.sh`, run the real matrix:

```sh
uv run python scripts/run_backend_corpus.py --real
scripts/install-dev-backends.sh --check
```

The stub fixture is not a proof engine, and mock-only feature names are not
real backend claims. See [backends.md](backends.md),
[v2-coverage.md](v2-coverage.md) and
[research/typed-kernel-probe.md](research/typed-kernel-probe.md) for measured
scope and evidence.

## Diagnose a failure or unexpected status

Run with `--format detailed` or `--format json` to inspect canonical
clauses, diagnostics, witnesses, attempt order and cache provenance. Diagnostic
codes and fail-closed meanings are catalogued in
[diagnostics.md](diagnostics.md); status precedence and gate behavior are in
[statuses.md](statuses.md) and [rules.md](rules.md).
