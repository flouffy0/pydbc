# Backends

See the [tutorial](tutorial.md), [how-to guides](how-to.md) and
[documentation reference](reference.md) for starting paths.

The core is backend-agnostic. Reference adapters ship as lazy entry points
inside `pyprove` (`pyprove.adapters`), and external backend executables are
declared in `pyproject.toml`; **the `pyprove` package has zero runtime
dependencies and never installs, imports or downloads a proof backend or
solver**.

| Adapter entry point | Proof strength | `proved` | Real status on the scalar fixture |
| --- | --- | --- | --- |
| `pyprove-adapter-mock` | unbounded (fixture) | Test only | not a real proof engine |
| `pyprove-adapter-crosshair` | none | Never | `double` -> `no_counterexample`, `bad` -> `failed` (counterexample) |
| `pyprove-adapter-esbmc` | bounded | Never | `double` -> `bounded_proved`, `bad` -> `failed` |
| `pyprove-adapter-touchstone` | unbounded | Yes (narrow scalar subset) | `double` -> `proved`, `bad` -> `failed` |
| `pyprove-adapter-nagini` | unbounded | Yes (narrow scalar subset) | `double` -> `proved`, `bad` -> `failed` |

The real statuses were measured on 2026-12-31 with CrossHair 0.0.119, ESBMC
9.0.2, Touchstone 1.62.0 and Nagini 1.3.1; see `scripts/run_real_backends.py`
and `docs/research/backend-bakeoff.md`. Importing `pyprove` never imports
`pyprove.adapters`; an adapter module is loaded only when its entry point runs.

## Measured scope

The measured scope of the pinned real backends is deliberately narrow and is
the only advertised proof scope:

- **Touchstone 1.62.0**: unbounded `proved` for loop-free, non-recursive,
  closed integer/boolean/float scalar functions with an ensures clause and the
  documented arithmetic/`old(param)` rules below. Strings are unsupported and
  imports return `unknown`.
- **Nagini 1.3.1**: unbounded `proved` for the documented scalar fragment plus
  finite and type-domain quantifiers, `implies`/`iff`, `let`, `typed`
  ascriptions and finite `for` loop invariants. Variants/recursion,
  methods/classes, field access, struct returns and pure-contract calls are
  unsupported.
- **CrossHair 0.0.119**: falsification only. It returns `no_counterexample` on
  a clean run or `failed` with a witness; it never returns `proved`.
- **ESBMC 9.0.2**: bounded checking only. It returns `bounded_proved` within
  explicit unwind bounds or `failed`, and never returns `proved`.

The typed-kernel probe (2027-01-02, [research/typed-kernel-probe.md](research/typed-kernel-probe.md))
found two non-scalar positive shapes outside the current advertised sentences:
Touchstone proved `list_len_positive` and Nagini proved `optional_default`.
Those are probe evidence only until a positive and a negative corpus case are
added and the matrix is regenerated under ADR-0028; the probe also recorded
blocked list indexing, string, dataclass, method and list-loop patterns. Do
not advertise those probe results as supported scope yet.

**Mock-only features**: the mock adapter is a conformance fixture, not a proof
engine. The features that only the mock fixture advertises are
variants/recursive variants, methods/classes/class invariants, field access,
struct/dataclass returns and field contracts, and pure-contract calls. Its
advertised full `v2_features` list exists for pipeline and status tests only;
no real backend proved those features in the measured corpus. Conformance
fixtures such as `examples/struct_return` and `examples/multi-backend` are not
proof showcases.

## Production installation: no backend dependency

A production install of `pyprove` contains the core, runtime and lazy adapter
entry points. It installs no solver, no backend binary and no solver package
(`Requires-Dist` is absent; Z3 and cvc5 are not dependencies). The user
selects which backend(s) to configure and supplies their commands; an
unconfigured entry point is never executed:

```toml
[tool.pyprove]
backend = "touchstone"

[tool.pyprove.backends.touchstone]
command = ["pyprove-adapter-touchstone"]
options = { touchstone_command = ["/opt/tools/touchstone"], touchstone_timeout_ms = 30000 }

[tool.pyprove.backends.esbmc]
command = ["pyprove-adapter-esbmc"]
options = { esbmc_command = ["/opt/tools/esbmc"], unwind = 4 }
```

A backend that is not configured is never invoked, so its executable may be
absent. If the configured backend is missing or fails to launch, verification
exits 2 with an actionable `PYPROVE-ADAPTER-001` error. Core commands
(`manifest`, `diff`, `retirement validate`) never need a backend. Run
`uv run python scripts/check_production_install.py` to build the wheel and
verify in an isolated venv that only `pyprove` is installed, all five entry
points describe, and importing `pyprove` loads no adapter module.

## Multiple backends and ordered candidates

Configure as many external backends as needed and select one backend or an
ordered candidate list. The list order is the deterministic aggregation order;
completion order never affects the result. Backend identifiers are named keys:
`[tool.pyprove] backend = ["a", "b"]` with
`[tool.pyprove.backends.<id>]` tables is the only multi-backend syntax;
numeric slot tables and implicit 0..9 ordering are rejected, and digits are
ordinary named ids only when an adapter descriptor advertises them:

```toml
[tool.pyprove]
backend = ["fast", "thorough"]
max_parallel = 2

[tool.pyprove.backends.fast]
command = ["/opt/adapters/fast-adapter"]
options = { mode = "quick" }

[tool.pyprove.backends.thorough]
command = ["/opt/adapters/thorough-adapter"]
options = { mode = "strict" }
```

Repeated CLI `--backend` options select the same ordered candidate list for one
run, and a target may override it with `@pyprove(backends=("a", "b"))` while
`@pyprove(backend="a")` remains the single-backend shorthand. Each candidate
is matched against its own adapter descriptor and `v2_features` capability
gate; an unsupported candidate is recorded as `unsupported` without
invoking its `verify` method. Candidate transport or descriptor failures
become `error` attempts. Eligible candidates run concurrently up to
`max_parallel` (default `4`), and aggregation is fail-closed as
documented in [statuses.md](statuses.md): `failed` and `error` dominate,
conflicts are reported with `PYPROVE-BACKEND-CONFLICT`, and only a complete
unbounded `proved` attempt can satisfy the strict gate.

A real-backend incremental cache example lives in `examples/incremental`
(two Nagini-provable targets covering loop invariants, a finite
`forall`/`implies` quantifier, `let`, `old`/`result` and `typed`).
With the pinned development Nagini 1.3.1 installed, its measured cold/warm run
is reproduced by `scripts/run_incremental_timing.py` and recorded in
`artifacts/verification/incremental-timing.json`; the warm run uses cache
with zero adapter spawns. The conformance multi-backend example is
`examples/multi-backend`, which configures two mock conformance backends
(`primary` proves, `secondary` returns `unknown`) so the ordered
`attempts` evidence and first-proved winner can be inspected without a real
solver:

```sh
uv run pyprove verify examples/multi-backend --fresh --require proved --all
```

## Development installation: test every backend

In the development checkout, `uv sync --locked` installs the pinned Python
backends CrossHair 0.0.119 and Touchstone 1.62.0 into the dev group. ESBMC
9.0.2 (a release binary verified against its pinned SHA-256) and Nagini 1.3.1
(installed in an isolated `uv tool` environment because it pins
`z3-solver==4.8.7`, incompatible with Touchstone's `z3-solver==4.16.0`) are
installed by a developer-only script:

```sh
cd ~/workspace/experimental/pyprove
scripts/install-dev-backends.sh
scripts/install-dev-backends.sh --check
uv run python scripts/run_real_backends.py
```

`--check` verifies the four installed pinned versions without downloading
anything. The installer is idempotent and is never called by `pyprove` core,
`uv build`, tests or production installs. Z3 is only a transitive dependency
of the development dependency group (Touchstone) or owned inside a backend's
own isolated environment (Nagini's `uv tool`); `z3-solver` is never a `pyprove`
runtime dependency or wheel `Requires-Dist` entry.

`scripts/run_real_backends.py` runs the real `crosshair`, `esbmc`,
`touchstone` and `nagini` adapters on the same two-function fixture and fails
with exit 2 if any backend is missing. It records the expected verdicts:
CrossHair `no_counterexample`/`failed`, ESBMC `bounded_proved`/`failed`, Touchstone
`proved`/`failed`, Nagini `proved`/`failed`.

Nothing in `scripts/install-dev-backends.sh` is called by the `pyprove` runtime,
by `uv build`, or by production installs.

## Backend validation corpus

`tests/fixtures/backends/corpus/` contains a deterministic 37-case v2 corpus
described by `corpus.json` (`pyprove.backend-corpus.v1`). Cases cover
multi-return branches, multiple clauses, `old(...)`, integer division and
modulo (including negative dividends and negative divisors), three-argument
`min`/`max`, IEEE-754 floats, strings, booleans, pure builtins (`abs`,
`min`, `max`), false postconditions for arithmetic, builtins and float
contracts, a loop and an import.
Each case records its kind, backend-specific `forbid_proved` constraints,
expected statuses and CPython witness inputs for negative cases. Eight v2 cases
cover typed literals/results, quantifiers/connectives, finite loop invariants,
loop and recursion variants, class invariants/methods, struct returns and a v2
negative case; unavailable backend features are expected to be `unsupported`.

The runner `scripts/run_backend_corpus.py` copies every fixture into an
isolated temporary project and verifies it through the `pyprove verify`
command directly. Classification is invariant-based:

- `unknown` is accepted for every case kind and is never treated as failure;
- a negative or out-of-subset case can never pass with `proved` or
  `bounded_proved`;
- CrossHair and ESBMC can never pass with `proved`;
- Touchstone and Nagini cannot pass with `proved` when a case forbids it
  (for example strings for both adapters, or floats for Nagini);
- a positive supported case must not report `failed`;
- diagnostic counterexamples are parsed when the backend supplies complete
  parameter assignments and replayed against CPython source functions;
- manifest witnesses for negative cases are always replayed in CPython and
  must satisfy the precondition and violate at least one postcondition.

The pinned real matrix now covers 37 cases x 4 backends x 2 runs = 296
observations; see `docs/v0-3-coverage.md` (ADR-010),
`docs/v0-4-coverage.md` (ADR-012), `docs/v0-6-coverage.md` (ADR-015) and
`docs/v2-coverage.md` for the evidence-gated scope decisions.

Run the hermetic stub pipeline without any real backend installed:

```sh
uv run python scripts/run_backend_corpus.py --stub --output artifacts/backend-corpus/stub.json
```

The stub adapter under `tests/backends/` only exercises the protocol and
classification plumbing; it is not a proof engine. Run the real pinned
development matrix with:

```sh
uv run python scripts/run_backend_corpus.py --real
```

The 37-case corpus and the typed-kernel probe
([research/typed-kernel-probe.md](research/typed-kernel-probe.md)) are the
measured evidence boundary; Scope claims outside them are not advertised, and
mock-only features remain conformance fixtures.

Real runs default to two repetitions per case, apply fixed
`PYTHONHASHSEED=0`, `TZ=UTC`, `LC_ALL=C.UTF-8` and per-backend timeouts, and
fail if a status matrix is unstable across repetitions, a forbidden `proved`
appears, a replay fails or any run exceeds 15 minutes. Artifacts are written
to `artifacts/backend-corpus/`: `matrix.json` (stable status matrix),
`timings.json` (host-dependent observations), `cli-transcript.jsonl` and
`report.md`. Real runs require the development backends described above; they
are never part of production installs or the default hermetic test suite.

## Adapting a backend

Reference adapters are lazy entry-point modules under `src/pyprove/adapters/`
(thin entry shims remain under `adapters/`); they speak
`pyprove-adapter/1`, advertise `v2_features` and translate v2 lazy-clause
obligations into a temporary harness
in the core-provided `run_dir` and invoke the external tool. The shared
translation helper is `src/pyprove/adapters/_harness.py`:

- CrossHair: translates requirements to leading `assert` statements and
  postconditions to `assert` before each return, then runs
  `crosshair check --analysis_kind=asserts <harness>`. A clean exit maps to
  `no_counterexample`, never `proved`. The v2 capability gate accepts base scalar
  clauses (`requires`, `ensures`, `result`, `old(EXPR)`, `typed_literals`,
  `let`, `implies`/`iff`) and returns `unsupported` for quantifiers, loops,
  variants, methods/classes, structs, field access and pure calls.
- ESBMC: translates to `__ESBMC_requires`/`__ESBMC_ensures` at the top of
  the function, adds `--ir --ir-ieee` (unbounded integer/real over-approximation)
  and `--unwind N`, and reports `bounded_proved` with explicit bounds, never
  `proved`. Use `esbmc_ir = false` for 64-bit bitvector semantics. The v2
  capability gate accepts base scalar clauses and parameter `old(param)` only;
  quantifiers, loops, variants, methods/classes, structs, field access, pure
  calls and non-parameter `old(EXPR)` return `unsupported`.
- Touchstone: emits `@require("...")`/`@ensure("...")` and runs
  `touchstone verify <harness> --func NAME --json --timeout MS`. It reports
  `proved` only for loop-free, non-recursive, closed integer/boolean/float
  scalar functions with an ensures clause. Per ADR-010 and the pinned 1.62.0
  trust base, `old(...)`, exact floor division/modulo, true division and
  IEEE-754 floats are enabled for this fragment; float proofs declare
  `floats: ieee754`. Strings remain `unsupported` (`TOUCHSTONE-STRING`)
  because Tool models strings only on U+0000..U+2FFFF, and imports leave the
  environment scope incomplete and return `unknown`. The v2 capability gate
  accepts base scalar clauses and parameter `old(param)`; quantifiers, loops,
  variants, methods/classes, structs, field access, pure calls and
  non-parameter `old(EXPR)` return `unsupported`.
- Nagini: emits `Requires`/`Ensures`/`Result`/`Old` and runs
  `nagini --verifier silicon <harness>`. `old(...)` maps to `Old(...)`.
  Per ADR-012, the harness lowers `min`/`max` with two or more statically
  integer-valued arguments into nested binary calls, and lowers `//`/`%` by
  a negative integer literal `-k` into `(-a) // k` and
  `a + k * ((-a) // k)` (including simple-name augmented assignments) in
  bodies and contracts. Positive integer literal divisors remain accepted.
  Per ADR-015, a variable `//`/`%` divisor is also accepted when it is an
  `int`-annotated parameter, a single `requires(...)` comparison proves it
  strictly positive (`y > 0`, `y >= 1`, reversed forms, or an integer
  constant `y > c` with `c >= 0` / `y >= c` with `c >= 1`), and the
  parameter is never rebound in the function body; the divisor expression is
  not rewritten and Nagini's positive-divisor semantics are used under that
  guard. True division, floats, strings, zero literals, unguarded or
  non-positive variable divisors, rebound or non-integer parameters,
  compound/expression divisors, one-argument or non-integer `min`/`max`
  remain explicit `unsupported` diagnostics before tool invocation, because
  of known Python-semantics gaps (negative-divisor issue 327) and
  solver/translation limits; imports or non-structural termination return
  `unknown`. For v2, Nagini accepts quantifiers (finite and type-domain),
  `implies`/`iff`, `let`, `typed` ascriptions, and finite `for` loops with
  `Invariant`. Termination variants, recursive variants, methods/classes,
  class invariants, field access, struct returns and pure-contract calls are
  gated as `unsupported` instead of being lowered to unsupported Nagini
  constructs.

The fresh v0.6 29-case matrix recorded 232 observations with 0 mismatches,
0 forbidden `proved`, 0 replay failures and 0 unstable statuses across two runs
per backend (see `docs/v0-6-coverage.md`). The current 37-case matrix extends
those cases with v2 grammar probes; see `docs/research/backend-corpus-matrix-v2.md`
and `docs/v2-coverage.md` for the measured results.

A backend can be added without touching the core. Implement `describe` and
`verify` over JSON Lines, pass `tests/conformance/`, and declare honest
capabilities and proof strength. Third-party adapters remain external
executables; adding one never requires changing `pyprove` or registering a
console script in this package.

## Local gate

Run the hermetic local gate with `scripts/check-gates.sh`; it runs
`uv sync --locked`, verifies pinned ruff 0.17.8 and ty 1.5.0, runs
`ruff format --check`, `ruff check --no-fix`, `ty check --error-on-warning`,
the pytest suite, the benchmark
contract test, `scripts/run_verification.py`, `uv build` and
`scripts/check_production_install.py`. Add `--real-backends` to also run
`scripts/install-dev-backends.sh --check`, `scripts/run_real_backends.py` and
`scripts/run_backend_corpus.py --real` in the development environment.
