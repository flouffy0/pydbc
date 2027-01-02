# pyprove

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![License: MIT OR Apache-2.0](https://img.shields.io/badge/license-MIT%20OR%20Apache--2.0-green.svg)](LICENSE-MIT)
[![Status: experimental](https://img.shields.io/badge/status-experimental-orange.svg)](CHANGELOG.md)

pyprove is experimental design-by-contract and static proof orchestration for
typed Python. Contracts are valid Python calls placed in the body of an
opt-in target, with lazy lambdas so normal execution never evaluates the
specification:

```python
from pyprove import ensures, pyprove, requires, result


@pyprove
def double(x: int) -> int:
    requires(lambda: x >= 0)
    ensures(lambda: result() >= x)
    return 2 * x
```

The `@pyprove` decorator only attaches target metadata and returns the exact
original function. Clause helpers are no-op calls; lambdas are not evaluated
unless you explicitly call `pyprove.runtime.check_contracts`.
`pyprove verify` extracts a canonical v2 manifest with CPython's AST without
importing user code, runs `ty` and `ruff` preflight checks, drives configured
out-of-process proof adapters through capability gates, and reports honest
per-obligation statuses. Only complete unbounded `proved` evidence satisfies
the strict gate.

## Quickstart

```sh
uv sync --locked
uv run pyprove manifest examples/quickstart --format json
uv run pyprove verify examples/quickstart --fresh --require proved --all
uv run pytest
```

`examples/quickstart` uses the conformance mock adapter configured in its
`pyproject.toml`; the mock is a protocol fixture, not a real proof engine.
Configure any external adapter that speaks `pyprove-adapter/1` for actual
proofs (see [Backends](#backends)).

Running bare `uv run pyprove` is equivalent to `uv run pyprove verify . --all`
with the pytest-like default `human` format, and `pyprove [PATH]` plus verify
options work without the subcommand. `--format detailed` keeps the detailed
per-obligation report, while `--format json` and `--format sarif` stay
deterministic and color-free:

```text
$ uv run pyprove examples/quickstart --fresh
============================= proof session starts =============================
platform linux -- Python 3.13.13, pyprove 0.2.1
collected 1 obligation

app.py .                                                                  [100%]
cache: hits=0 fresh=1 adapter_spawns=2

=================================== 1 proved ===================================
```

`pyprove verify` checks every contracted target under the configured `paths`
(or exact `--function` filters). It never generates, updates, deletes or
rewrites test files. `--fresh` skips cache reads and re-proves while still
writing fresh cache entries; `--no-cache` disables both cache reads and
writes.

## Specification grammar

The v2 surface uses `@pyprove(opts...)` as the only target decorator and
literal no-op calls as clauses:

- function and method prologue: `requires(lambda: EXPR)`,
  `ensures(lambda: EXPR)`, and `variant(lambda: MEASURE)` for recursive
  functions;
- loop body head: `invariant(lambda: EXPR)` and
  `variant(lambda: MEASURE)` (a finite `for range(...)` needs no variant);
- class body head: `invariant(lambda self: EXPR)`;
- expressions: `forall`, `exists`, `implies`, `iff`, `let`, `typed`,
  `result()` / `result(Type)`, and `old(EXPR)`.

A larger typed, loop and struct-return example lives in
`examples/struct_return/app.py`:

```python
from dataclasses import dataclass

from pyprove import ensures, forall, implies, invariant, pyprove, requires, result, typed, variant


@dataclass(frozen=True)
class Summary:
    total: int
    count: int


@pyprove(backend="mock", timeout_ms=120_000)
def summarize(values: list[int], n: int) -> Summary:
    requires(lambda: n >= 0 and n <= len(values))
    requires(lambda: forall(int, lambda i: implies(i >= 0, implies(i < n, values[i] >= 0))))
    ensures(lambda: result(Summary).count == n)
    ensures(lambda: result(Summary).total >= typed(0, int))
    total = 0
    i = 0
    while i < n:
        invariant(lambda: 0 <= i <= n)
        invariant(lambda: total >= 0)
        variant(lambda: n - i)
        total += values[i]
        i += 1
    return Summary(total, i)
```

Run it with `uv run pyprove verify examples/struct_return --fresh --require proved --all`
(again using the conformance mock). Real adapters return `unsupported` for
features outside their declared capability set; see `docs/grammar.md` for the
complete EBNF, placement rules, scope rules, diagnostics and versions.

## Backends

Adapters are external executables speaking `pyprove-adapter/1` JSON Lines on
stdin/stdout. `pyprove` is backend-agnostic: it never bundles, installs,
imports or downloads a proof engine or solver. Any user-supplied adapter can
be configured by name; the lazy reference entry points shipped with
`pyprove` (`pyprove-adapter-{mock,crosshair,esbmc,touchstone,nagini}`) are
optional convenience shims, and `mock` is a conformance fixture rather than
a proof engine. Measured scope and corpus evidence for the reference adapters
live in [docs/backends.md](docs/backends.md).

Configure one or more backends in `pyproject.toml`. A string selects a single
backend, while an ordered list selects multiple candidates for each
obligation:

```toml
[tool.pyprove]
backend = ["primary", "secondary"]
max_parallel = 2
cache_dir = ".pyprove/cache"

[tool.pyprove.backends.primary]
command = ["path/to/primary-adapter"]
options = { mode = "strict" }

[tool.pyprove.backends.secondary]
command = ["path/to/secondary-adapter"]
```

- **Selection**: repeated CLI `--backend ID` options override
  `PYPROVE_BACKEND` and `[tool.pyprove].backend`. A target can override
  candidates with `@pyprove(backends=("a", "b"))` or the single-backend
  shorthand `@pyprove(backend="a")`; using both on one target is rejected,
  and method options override class defaults. Unknown, empty or duplicate
  backend names fail closed. Backend identifiers are named keys; numeric slot
  tables such as `[tool.pyprove.backends.0]` and implicit 0..9 ordering are
  rejected, and digits are ordinary named ids only when an adapter descriptor
  advertises them.
- **Capability gates**: each candidate's adapter descriptor is checked
  against the obligation's required `v2_features` before `verify` is
  invoked. A missing capability becomes an `unsupported` attempt without
  calling that candidate, and can never be upgraded to `proved`.
- **Execution**: eligible candidates run independently and concurrently up to
  `max_parallel` (default `4`), each with its own options, timeout,
  descriptor cache and spawn count. Attempts are always ordered by the
  configured candidate order, never by completion order.
- **Fail-closed aggregation**: any `failed` attempt makes the obligation
  `failed`; otherwise any `error` attempt makes it `error`. When a
  complete `proved` attempt conflicts with a `failed` or `error` attempt,
  the aggregate reports `PYPROVE-BACKEND-CONFLICT`. Only when no
  `failed` or `error` attempt exists can the first complete unbounded
  `proved` attempt in candidate order satisfy the obligation. Partial,
  bounded, trusted or runtime-only evidence never combines into `proved`,
  and the strict `proved` gate is unchanged.
- **Attempts and cache**: every candidate verdict stays attached as a
  deterministic `attempts` list in JSON, human and SARIF output. The cache
  is local, per candidate and only reused for complete `proved` evidence;
  cached proved attempts still run all other candidates so conflicts are
  detected.

A multi-backend conformance example lives in `examples/multi-backend`:

```sh
uv run pyprove verify examples/multi-backend --fresh --require proved --all
```

Production installs of `pyprove` carry zero backend dependencies: users
configure only the adapters they choose. Development installs test the real
reference backends with `scripts/install-dev-backends.sh`,
`scripts/run_real_backends.py` and `scripts/run_backend_corpus.py --real`;
`scripts/check-gates.sh` runs the hermetic local gate and
`--real-backends` adds the pinned tool check, smoke test and real corpus.
Z3 is only a transitive development dependency or owned by a backend's
isolated environment, never a `pyprove` dependency. See
[docs/adapter-protocol.md](docs/adapter-protocol.md),
[docs/backends.md](docs/backends.md) and
[docs/research/backend-bakeoff.md](docs/research/backend-bakeoff.md).

## Incremental proof and cache reuse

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
`scripts/install-dev-backends.sh`; see [docs/backends.md](docs/backends.md)).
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

## How it works

1. **Extraction**: CPython's AST parses targets and clauses without executing
   user code. The extractor validates types, placement, scope, quantifiers,
   bounds and variants, then emits `pyprove.manifest.v2` with
   `pyprove.contract.v2` and `pyprove.canonical.v2`.
2. **Preflight**: `ty` and `ruff` check the project and generated shadow
   predicate modules. Preflight failures exit 2 and never become `proved`.
3. **Capability gate and adapters**: each obligation's required v2 features
   are checked against every candidate's adapter descriptor. Eligible
   candidates run concurrently and independently; missing capabilities fail
   closed as per-candidate `unsupported` attempts.
4. **Evidence and gate**: per-candidate attempts are aggregated fail-closed
   and evidence is downgraded unless the backend, scope, assumptions and
   trusted-item report satisfy the strict `proved` gate. Only complete
   unbounded `proved` evidence passes; bounded, trusted, runtime-only,
   unknown, unsupported, failed and error never do, and conflicting verdicts
   cannot be averaged into a proof.
5. **Cache and rules**: local cache hits are reusable only for complete
   `proved` evidence under the same contract, implementation, tool, options
   and environment digests. Path-scoped rules, vacuity checks, diffs and test
   retirement validation remain available.

## What this does not do

- It does not prove arbitrary dynamic Python, async code, generators,
  comprehensions, exceptions, C extensions, native kernels or complete Python
  semantics.
- It does not infer loop invariants or termination measures; missing
  invariants/variants are fail-closed diagnostics.
- It does not claim all adapters support every grammar feature: capabilities
  are declared per adapter and enforced by the core. The mock adapter is not a
  proof engine, CrossHair is only a falsifier, and ESBMC is bounded.
- The opt-in runtime checker supports finite but bounded quantifiers, typed
  built-in/container literals, declared pure/predicate calls, `old`/`result`
  and safe builtins; it fails closed on type domains, heap/struct access,
  methods/classes and loop invariants/variants.
- It never generates, updates or deletes tests; retirement validation only
  checks explicit evidence records.
- It does not treat local cache hits as portable proof certificates.
- It does not install proof backends automatically.

## Documentation

- `docs/grammar.md`: complete v2 grammar, types, placement, semantics,
  diagnostics and versions.
- [docs/diagnostics.md](docs/diagnostics.md): complete diagnostic-code catalog
  with meanings, likely fixes, owning modules and fail-closed behavior.
- `docs/v2-coverage.md`: implemented v2 coverage, capability matrix, stub and
  real corpus evidence.
- `docs/contracts.md`: manifest, extraction and preflight contract model.
- [docs/stability.md](docs/stability.md): public stability contract, supported versions and deprecation policy.
- [docs/api.md](docs/api.md): public Python, CLI, adapter entry point and schema inventory.
- `docs/adapter-protocol.md`: adapter JSON Lines protocol and capability
  fields.
- `docs/backends.md`: backend setup, measured scope and corpus evidence.
- `docs/cli.md`, `docs/statuses.md`, `docs/cache.md`, `docs/rules.md`,
  `docs/verification.md`, `docs/benchmarks.md`, `docs/ci.md`,
  `docs/test-retirement.md` and `docs/sarif.md`.
- `docs/research/backend-corpus-matrix.md` and
  `docs/research/backend-bakeoff.md`: measured research evidence.

## Development

```sh
uv sync --locked
scripts/check-gates.sh
uv run pytest
uv run python scripts/run_verification.py
uv run --frozen python scripts/run_incremental_timing.py   # optional Nagini timing
scripts/check-gates.sh --real-backends   # optional pinned development backends
```

The gate pins `ruff==0.17.8` and `ty==1.5.0` exact versions, runs
`ruff format --check`, `ruff check --no-fix` and
`ty check --error-on-warning`, the test suite, the benchmark contract test,
the deterministic verification artifact script, wheel/sdist build and a
production-install isolation check. Source, docs, schemas and tests are ASCII.
`uv.lock` is committed and `--frozen` is used in reproducible commands.

## Contributing and security

See `CONTRIBUTING.md` for contribution guidance. Report vulnerabilities
privately through GitHub private vulnerability reporting as described in
`SECURITY.md`; do not open a public issue for security reports.

## License

pyprove is dual-licensed under `MIT OR Apache-2.0` at your option. See
`LICENSE-MIT` and `LICENSE-APACHE`.
