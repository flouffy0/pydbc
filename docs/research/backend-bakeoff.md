# Backend bake-off decision (2026-12-31)

## Environment

The implementation environment had Python 3.13.13 and uv; no `crosshair`,
`esbmc`, `nagini`, `touchstone`, `z3` or `cvc5` executables were installed.
No real backend could be executed here, so no real backend is claimed as
validated and no `proved` adapter is shipped.

## Research evidence

- CrossHair is a concolic falsifier, not a prover; its documentation states
  that absence of a counterexample does not guarantee a property, and symbolic
  float modelling has produced false counterexamples
  (https://crosshair.readthedocs.io/en/latest/limitations.html,
  https://github.com/pschanely/CrossHair/issues/455).
- Nagini is a deductive verifier for a statically typed Python subset with
  body annotations and loop invariants; version 1.3.1 had a soundness bug for
  `//`/`%` with negative divisors
  (https://github.com/marcoeilers/nagini/issues/327).
- ESBMC-Python is bounded by default and uses 64-bit bitvectors for `int`
  unless `--ir`/`--ir-ieee` are used; string, dynamic typing and native-library
  models are partial (https://esbmc.github.io/docs/python/limitations).
- Touchstone reports `PROVED`/`REFUTED`/`UNKNOWN` for a subset and has a
  machine-checked core, but its own todo says the symbolic executor is not yet
  covered by that core (https://github.com/CharlesCNorton/touchstone).
- VeriPy is a 2026 research prototype; its assurance argument says the complete
  Python-to-model correspondence has not been mechanized
  (https://astrio-labs.github.io/veripy/reference/assurance-argument/).
- PyVeriBench notes that bounded executors can mis-model Python semantics and
  replayed counterexamples before counting them, and treats
  counterexample-freedom as weaker than verified
  (https://neurips.cc/virtual/2026/171472).

## Decision

1. Accept the CrossHair adapter only as falsification (`proof_strength:
   none`); a clean exit maps to `unknown`, never `proved`.
2. Accept the ESBMC adapter only as bounded (`proof_strength: bounded`); it
   reports `bounded_proved` with explicit bounds and an incomplete scope.
3. **Fallback for the proved backend:** ship no real `proved` adapter in this
   iteration. The core, mock adapter, status/gate, cache, rules and protocol
   are exercised without claiming a real proof. Implementing Nagini, Touchstone
   or a translated ESBMC proved fragment requires a later pinned bake-off with
   real executables and differential CPython evidence; until then `pydbc`
   reports `unsupported`, `unknown` or `bounded_proved` honestly.
