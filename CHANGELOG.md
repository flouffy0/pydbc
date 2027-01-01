# Changelog

## 0.1.0 - 2026-12-31

- Initial experimental pyprove package: zero-dependency string contract
  decorators, AST-only manifest extraction, typed predicate preflight,
  `pyprove-adapter/1` protocol, honest statuses and strict gate.
- Conservative per-obligation cache with modular opt-in and benchmark harness.
- Project rules, expiring baselines, contract anti-weakening, vacuity checks
  and retirement-record validation.
- Mock, CrossHair (falsification) and ESBMC (bounded) adapters; proved backend
  bake-off fallback.
- Evidence-gated proved coverage expansion: Touchstone `old(...)`, floor/true division, modulo and IEEE-754 floats; Nagini positive-literal floor/modulo and two-argument integer `min`/`max`; 20-case backend corpus.
- Nagini source-to-source lowering for multi-argument integer min/max and negative integer literal floor/modulo divisors (ADR-012); backend corpus expanded to 25 cases.
- Deterministic CLI verification artifacts under `artifacts/verification/` and SARIF output.
- Security hardening: grammar-validated safe AST runtime contract evaluator replacing eval/function-globals access; GitHub Actions pinned to commit SHAs; Dependabot monitoring, vulnerability alerts, secret scanning push protection and private vulnerability reporting enabled.
- Guarded positive variable divisors in the Nagini proved subset (ADR-015): `//`/`%` by a non-rebound `int` parameter proven strictly positive by a single `@requires` comparison; backend corpus expanded to 29 cases; real 29-case matrix recorded 232 observations with 0 mismatches, 0 forbidden proved, 0 replay failures and stable observations.
