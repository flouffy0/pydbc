# Backend bake-off report (2026-12-31)

## Environment and pinned versions

- Host: Arch Linux x86_64, Python 3.13.13, uv 0.11.17.
- CrossHair 0.0.119 (`crosshair-tool` dev dependency, z3-solver 4.16.0.0).
- Touchstone 1.62.0 (`touchstone-prover` dev dependency, z3-solver 4.16.0, cvc5 1.3.4).
- ESBMC 9.0.2 Linux x86_64 release archive (built-in Z3, Bitwuzla, Boolector, CVC5), installed to `~/.local/opt/esbmc`, symlink `~/.local/bin/esbmc`.
- Nagini 1.3.1 installed as an isolated `uv tool` (Python 3.13, JPype 1.7.1, z3-solver 4.8.7.0, Java 27 runtime). It is isolated because its pinned Z3 conflicts with Touchstone's Z3.

## Real fixture result

Source: `double(x)` with `@requires("x >= 0")` and
`@ensures("result >= x")`, plus `bad(x)` with the false postcondition
`result > x`. Command: `uv run python scripts/run_real_backends.py`, 2026-12-31.

| Backend | `double` | `bad` | Notes |
| --- | --- | --- | --- |
| crosshair | `unknown` | `failed` (counterexample, e.g. `when calling bad(0)`) | Falsifier only; clean exit is not proof |
| esbmc | `bounded_proved` (unwind 2, `--ir --ir-ieee`) | `failed` | Bounded verification, never `proved`; integer/real mode is an over-approximation |
| touchstone | `proved` | `failed` (counterexample `x=0`) | Corroborated by z3 + cvc5; harness uses `@require`/`@ensure` |
| nagini | `proved` | `failed` (postcondition may not hold) | Silicon backend, 12-15 s for the simple fixture |

The script exits 0 only when all four status maps match; missing tools exit 2.
All four real adapters passed on 2026-12-31.

## Soundness boundaries recorded in the adapters

- CrossHair is a concolic falsifier; its documentation states that absence of a
  counterexample does not guarantee a property
  (https://crosshair.readthedocs.io/en/latest/limitations.html), and its
  symbolic float model has produced false counterexamples
  (https://github.com/pschanely/CrossHair/issues/455). Adapter proof strength
  is `none`.
- ESBMC-Python is bounded by default and uses 64-bit bitvectors unless
  `--ir`/`--ir-ieee`; string and dynamic typing models are partial
  (https://esbmc.github.io/docs/python/limitations). Adapter proof strength is
  `bounded`, scope remains incomplete, and `bounds` records the unwind and
  integer mode.
- Touchstone reports partial correctness; the adapter adds a structural
  loop-free/non-recursive/no-unknown-call termination check, requires a closed
  environment (no remaining imports), and excludes `old(...)`,
  division/modulo, floats and strings from the proved subset. It reports
  `proved` only when all scope fields are complete. Its trust tier is the
  machine-checked Rocq core plus modeled subset
  (https://github.com/CharlesCNorton/touchstone).
- Nagini 1.3.1 had a documented soundness bug for `//`/`%` with negative
  divisors (https://github.com/marcoeilers/nagini/issues/327). The adapter
  excludes division/modulo, floats, strings and `min`/`max` calls, requires
  structural termination and a closed environment, and reports `proved` only
  for that narrow subset.
- PyVeriBench notes that bounded executors can mis-model Python semantics and
  treats counterexample-freedom as weaker than verified
  (https://neurips.cc/virtual/2026/171472).

## Decision

- Ship CrossHair as falsification only.
- Ship ESBMC as bounded only.
- Ship Touchstone and Nagini as narrow `proved` adapters with explicit
  exclusions and complete-scope enforcement in the adapter.
- Keep the mock adapter for deterministic protocol/cache/rule tests.
- Production installs install none of these; all are development/test tools
  selected by the user through `[tool.pydbc.backends.*]`.
