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
  environment (no remaining imports), and per ADR-010 enables `old(param)`,
  exact floor division/modulo, true division and IEEE-754 floats inside the
  documented scalar fragment. Float proofs declare `floats: ieee754`.
  Strings remain excluded because the pinned 1.62.0 trust base models only
  the SMT-LIB alphabet U+0000..U+2FFFF. It reports `proved` only when all
  scope fields are complete. Its trust tier is the machine-checked Rocq core
  for `old`, exact floor/modulo and IEEE-754 floats plus the modeled subset
  (https://github.com/CharlesCNorton/touchstone).
- Nagini 1.3.1 had a documented soundness bug for `//`/`%` with negative
  divisors (https://github.com/marcoeilers/nagini/issues/327). Per ADR-012,
  the adapter keeps positive integer literal divisors and lowers negative
  integer literal divisors to exact positive-divisor expressions, lowers
  multi-argument integer `min`/`max` to nested binary calls, allows
  `old(...)`, and excludes true division, floats, strings, zero/non-literal
  divisors and one-argument/non-integer `min`/`max`. Per ADR-015, it also
  accepts a variable `//`/`%` divisor only when it is an `int` parameter
  proven strictly positive by a single `@requires` comparison and never
  rebound in the body; unguarded, non-positive, rebound, non-integer and
  expression divisors stay excluded. It requires structural termination and a
  closed environment, and reports `proved` only for that narrow subset.
- PyVeriBench notes that bounded executors can mis-model Python semantics and
  treats counterexample-freedom as weaker than verified
  (https://neurips.cc/virtual/2026/171472).

## Adapter expansion evidence (v0.3, ADR-010)

The v0.3 plan revalidated the narrow scopes with positive and negative probes
against the pinned tools and a fresh 20-case x 4-backend x 2-run matrix
(160 observations through the direct `pyprove verify` CLI). Touchstone proved
`old(...)`, floor/modulo and float fixtures and refuted their false
postconditions; Nagini proved positive-literal floor/modulo and two-argument
integer `min`/`max`, refuted false contracts, and returned `unsupported`
for negative divisors and other excluded shapes. The corpus recorded 0
mismatches, 0 forbidden `proved` results, 0 replay failures and stable
observations; details and timings are in
`docs/research/backend-corpus-matrix.md` and `docs/v0-3-coverage.md`.
Remaining exclusions stay fail-closed until a later evidence-backed change.

## Nagini lowering evidence (v0.4, ADR-012)

Direct Nagini checks on 2026-12-31 showed a translation failure for
three-argument `min`/`max`, while nested binary forms proved true contracts
and refuted false ones in about 10-12 s. For positive `k`, integer Python
semantics give `a // (-k) == (-a) // k` and
`a % (-k) == a + k * ((-a) // k)`; rewritten probes proved true contracts
and refuted false ones, whereas float and true-division probes still failed
and remain excluded. The fresh 25-case x 4-backend x 2-run matrix
(200 observations through the direct CLI) recorded 0 mismatches, 0 forbidden
`proved`, 0 replay failures and stable observations; details are in
`docs/research/backend-corpus-matrix.md` and `docs/v0-4-coverage.md`.

## Guarded variable divisor evidence (v0.6, ADR-015)

Direct Nagini and Touchstone probes on 2026-12-31 showed that with
`@requires` establishing `y > 0` or `y >= 1`, Nagini proves Python floor
division and modulo identities for negative dividends (for example
`x == -7` with `result * y <= x < (result + 1) * y` for `//` and
`0 <= result < y` for `%`) and refutes false postconditions, while
unconstrained variable division still does not verify. The adapter therefore
accepts only syntactically guarded, non-rebound `int` parameter divisors and
keeps all other variable divisor shapes fail-closed; the fresh 29-case real
matrix details are in `docs/research/backend-corpus-matrix.md` and
`docs/v0-6-coverage.md`.

The fresh v0.6 29 cases x 4 backends x 2 runs matrix
(232 observations through the direct CLI) recorded
0 mismatches, 0 forbidden `proved`,
0 invalid witness replays, 0 invalid diagnostic replays and
0 unstable statuses across runs (1960.43 s total wall time,
each run <= 900 s); details are in `docs/research/backend-corpus-matrix.md` and
`docs/v0-6-coverage.md`.

## Decision

- Ship CrossHair as falsification only.
- Ship ESBMC as bounded only.
- Ship Touchstone and Nagini as narrow `proved` adapters with explicit
  exclusions and complete-scope enforcement in the adapter.
- Keep the mock adapter for deterministic protocol/cache/rule tests.
- Production installs install none of these; all are development/test tools
  selected by the user through `[tool.pyprove.backends.*]`.
