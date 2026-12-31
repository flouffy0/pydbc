# pyprove

`pyprove` is experimental design-by-contract and static proof orchestration for
typed Python. The PyPI distribution and the Python import package are both
named `pyprove`. Contracts are written as string decorators:

```python
from pyprove import ensures, requires


@requires("x >= 0")
@ensures("result >= x")
def double(x: int) -> int:
    return 2 * x
```

The decorators only attach metadata and return the original function; they
never evaluate contracts or run proofs at runtime. `pyprove verify` extracts a
canonical manifest with CPython's AST without importing user code, runs
`ty` and `ruff` preflight checks, drives configured out-of-process adapters,
and reports honest per-obligation statuses. Only complete unbounded `proved`
evidence satisfies the strict gate.

## Quickstart

```sh
uv sync --locked
uv run pyprove manifest examples/quickstart --format json
uv run pyprove verify examples/quickstart --fresh --require proved --all
uv run pytest
```

## Backends

Adapters are executables that speak `pyprove-adapter/1` JSON Lines on
stdin/stdout. `pyprove` ships lazy reference entry points
(`pyprove-adapter-{mock,crosshair,esbmc,touchstone,nagini}`), but no proof
backend or solver. Configure the adapter and backend commands you choose in
`pyproject.toml`:

```toml
[tool.pyprove]
backend = "mock"
cache_dir = ".pyprove/cache"

[tool.pyprove.backends.mock]
command = ["pyprove-adapter-mock"]
```

The mock adapter is a conformance fixture, not a real proof engine. The
CrossHair adapter is a falsifier and never returns `proved`; ESBMC is bounded
and returns `bounded_proved`; Touchstone and Nagini are narrow `proved`
adapters with explicit scope exclusions. Production installs of `pyprove` carry
zero backend dependencies: users configure only the backends they choose.
Development installs test all four real backends with
`scripts/install-dev-backends.sh` and `scripts/run_real_backends.py`.
`scripts/install-dev-backends.sh --check` verifies the pinned versions without
downloading, and `scripts/check-gates.sh` runs the hermetic local gate
(`--real-backends` adds the real smoke test and corpus). Z3 is only a
transitive development dependency or owned by a backend's isolated
environment, never a `pyprove` dependency. See `docs/backends.md` and
`docs/research/backend-bakeoff.md`.

## Documentation

See `docs/cli.md`, `docs/contracts.md`, `docs/statuses.md`, `docs/cache.md`,
`docs/adapter-protocol.md`, `docs/rules.md`, `docs/backends.md`,
`docs/test-retirement.md`, `docs/benchmarks.md`, and `docs/ci.md`.

## What this does not do

- It does not prove dynamic Python, loops, classes, mutation or native kernels in v0.
- It does not replace tests in bulk; retirement requires explicit evidence.
- It does not treat local cache hits as portable proof certificates.
- It does not install proof backends automatically.
