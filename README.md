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
Install and configure a real backend from the table below for actual proofs.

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

| Adapter | Proof strength | Scope and v2 capability limits |
| --- | --- | --- |
| `mock` | fixture only | Conformance fixture, never a real proof engine; claims all v2 features for pipeline tests. |
| `crosshair` | none (falsifier) | Never returns `proved`; base scalar clauses, `result()`, `old(EXPR)`, `typed`, `let`, `implies`/`iff`. Quantifiers, loops/invariants/variants, methods/classes, structs and pure calls are `unsupported`. |
| `esbmc` | bounded | Returns `bounded_proved` with explicit unwind bounds and `--ir`; base scalar clauses like CrossHair. Quantifiers, loops/invariants/variants, methods/classes, structs and non-parameter `old(EXPR)` are `unsupported`. |
| `touchstone` | unbounded (narrow) | Loop-free scalar integer/boolean/float fragment; base scalar clauses and `old(param)`. Quantifiers, loops/invariants/variants, methods/classes, structs, pure calls and non-parameter `old(EXPR)` are `unsupported`. |
| `nagini` | unbounded (narrow) | Base clauses plus bounded and type-domain quantifiers and finite `for` loop invariants. Variants, recursive variants, methods/classes, class invariants, struct returns, field access and pure-contract calls are `unsupported`. |

The core enforces each adapter's advertised `v2_features` before invoking a
backend; a capability mismatch becomes `unsupported` evidence and can never be
upgraded to `proved`. Production installs of `pyprove` carry zero backend
dependencies: users configure only the backends they choose. Development
installs test the four real backends with `scripts/install-dev-backends.sh`,
`scripts/run_real_backends.py` and `scripts/run_backend_corpus.py --real`.
`scripts/check-gates.sh` runs the hermetic local gate; `--real-backends` adds
the pinned tool check, smoke test and real corpus. Z3 is only a transitive
development dependency or owned by a backend's isolated environment, never a
`pyprove` dependency. See `docs/backends.md` and
`docs/research/backend-bakeoff.md`.

## How it works

1. **Extraction**: CPython's AST parses targets and clauses without executing
   user code. The extractor validates types, placement, scope, quantifiers,
   bounds and variants, then emits `pyprove.manifest.v2` with
   `pyprove.contract.v2` and `pyprove.canonical.v2`.
2. **Preflight**: `ty` and `ruff` check the project and generated shadow
   predicate modules. Preflight failures exit 2 and never become `proved`.
3. **Capability gate and adapters**: each obligation's required v2 features
   are checked against the adapter descriptor. Supported obligations are sent
   to the adapter; unsupported features fail closed with diagnostics.
4. **Evidence and gate**: evidence is downgraded unless the backend, scope,
   assumptions and trusted-item report satisfy the strict `proved` gate.
   Only complete unbounded `proved` evidence passes; bounded, trusted,
   runtime-only, unknown, unsupported, failed and error never do.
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
- It does not replace tests in bulk; retirement requires explicit evidence.
- It does not treat local cache hits as portable proof certificates.
- It does not install proof backends automatically.
- It does not support v0.1 string decorators or v1 manifests; both are
  rejected with explicit migration diagnostics (`PYPROVE-MIGRATION-V1`).

## Documentation

- `docs/grammar.md`: complete v2 grammar, types, placement, semantics,
  diagnostics and versions.
- `docs/v2-coverage.md`: implemented v2 coverage, capability matrix, stub and
  real corpus evidence.
- `docs/contracts.md`: manifest, extraction and preflight contract model.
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
scripts/check-gates.sh --real-backends   # optional pinned development backends
```

The gate pins `ruff==0.17.6` and `ty==0.0.110` exact versions, runs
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
