# Backends

The core is backend-agnostic. Reference adapters ship as lazy entry points
inside `pydbc` (`pydbc.adapters`), and external backend executables are
declared in `pyproject.toml`; **the `pydbc` package has zero runtime
dependencies and never installs, imports or downloads a proof backend or
solver**.

| Adapter entry point | Proof strength | `proved` | Real status on the scalar fixture |
| --- | --- | --- | --- |
| `pydbc-adapter-mock` | unbounded (fixture) | Test only | not a real proof engine |
| `pydbc-adapter-crosshair` | none | Never | `double` -> `unknown`, `bad` -> `failed` (counterexample) |
| `pydbc-adapter-esbmc` | bounded | Never | `double` -> `bounded_proved`, `bad` -> `failed` |
| `pydbc-adapter-touchstone` | unbounded | Yes (narrow scalar subset) | `double` -> `proved`, `bad` -> `failed` |
| `pydbc-adapter-nagini` | unbounded | Yes (narrow scalar subset) | `double` -> `proved`, `bad` -> `failed` |

The real statuses were measured on 2026-12-31 with CrossHair 0.0.119, ESBMC
9.0.2, Touchstone 1.62.0 and Nagini 1.3.1; see `scripts/run_real_backends.py`
and `docs/research/backend-bakeoff.md`. Importing `pydbc` never imports
`pydbc.adapters`; an adapter module is loaded only when its entry point runs.

## Production installation: no backend dependency

A production install of `pydbc` contains the core, runtime and lazy adapter
entry points. It installs no solver, no backend binary and no solver package
(`Requires-Dist` is absent; Z3 and cvc5 are not dependencies). The user
selects which backend(s) to configure and supplies their commands; an
unconfigured entry point is never executed:

```toml
[tool.pydbc]
backend = "touchstone"

[tool.pydbc.backends.touchstone]
command = ["pydbc-adapter-touchstone"]
options = { touchstone_command = ["/opt/tools/touchstone"], touchstone_timeout_ms = 30000 }

[tool.pydbc.backends.esbmc]
command = ["pydbc-adapter-esbmc"]
options = { esbmc_command = ["/opt/tools/esbmc"], unwind = 4 }
```

A backend that is not configured is never invoked, so its executable may be
absent. If the configured backend is missing or fails to launch, verification
exits 2 with an actionable `PYDBC-ADAPTER-001` error. Core commands
(`manifest`, `diff`, `retirement validate`) never need a backend. Run
`uv run python scripts/check_production_install.py` to build the wheel and
verify in an isolated venv that only `pydbc` is installed, all five entry
points describe, and importing `pydbc` loads no adapter module.

## Development installation: test every backend

In the development checkout, `uv sync` installs the Python backends
CrossHair and Touchstone into the dev group. ESBMC (a release binary) and
Nagini (isolated because it pins `z3-solver==4.8.7`, incompatible with
Touchstone's `z3-solver==4.16.0`) are installed by a developer-only script:

```sh
cd ~/workspace/experimental/pydbc
uv sync
scripts/install-dev-backends.sh
uv run python scripts/run_real_backends.py
```

`scripts/run_real_backends.py` runs the real `crosshair`, `esbmc`,
`touchstone` and `nagini` adapters on the same two-function fixture and fails
with exit 2 if any backend is missing. It records the expected verdicts:
CrossHair `unknown`/`failed`, ESBMC `bounded_proved`/`failed`, Touchstone
`proved`/`failed`, Nagini `proved`/`failed`.

Nothing in `scripts/install-dev-backends.sh` is called by the `pydbc` runtime,
by `uv build`, or by production installs.

## Adapting a backend

Reference adapters are lazy entry-point modules under `src/pydbc/adapters/`
(compatibility shims remain under `adapters/`); they speak
`pydbc-adapter/1`, translate pydbc string contracts into a temporary harness
in the core-provided `run_dir` and invoke the external tool. The shared
translation helper is `src/pydbc/adapters/_harness.py`:

- CrossHair: translates requirements to leading `assert` statements and
  postconditions to `assert` before each return, then runs
  `crosshair check --analysis_kind=asserts <harness>`. A clean exit maps to
  `unknown`, never `proved`.
- ESBMC: translates to `__ESBMC_requires`/`__ESBMC_ensures` at the top of
  the function, adds `--ir --ir-ieee` (unbounded integer/real over-approximation)
  and `--unwind N`, and reports `bounded_proved` with explicit bounds, never
  `proved`. Use `esbmc_ir = false` for 64-bit bitvector semantics.
- Touchstone: emits `@require("...")`/`@ensure("...")` and runs
  `touchstone verify <harness> --func NAME --json --timeout MS`. It reports
  `proved` only for loop-free, non-recursive, closed pure scalar functions with
  an ensures clause and no `old(...)`; imports leave the environment scope
  incomplete and return `unknown`.
- Nagini: emits `Requires`/`Ensures`/`Result`/`Old` and runs
  `nagini --verifier silicon <harness>`. `old(...)` maps to `Old(...)`.
  The accepted subset excludes division/modulo and floats to avoid known
  Python-semantics gaps; imports or non-structural termination return
  `unknown`.

A backend can be added without touching the core. Implement `describe` and
`verify` over JSON Lines, pass `tests/conformance/`, and declare honest
capabilities and proof strength. Third-party adapters remain external
executables; adding one never requires changing `pydbc` or registering a
console script in this package.
