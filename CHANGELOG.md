# Changelog

## 0.2.1 - 2027-01-02

- Pinned development tools upgraded to ruff 0.17.8 and ty 1.5.0, with matching gate checks and documentation updates; no runtime or CLI behavior changes.

## 0.2.0 - 2027-01-01

- v2 lazy specification surface centered on opt-in `@pyprove` targets and literal no-op clauses (`requires`, `ensures`, `invariant`, `variant`, `forall`, `exists`, `implies`, `iff`, `let`, `old`, `result`, `typed`), with AST-only `pyprove.manifest.v2` / `pyprove.contract.v2` extraction, canonicalization, structured fail-closed diagnostics and explicit v0.1/v1 migration rejection.
- Safe restricted runtime evaluator for the supported v2 subset (bounded finite quantifiers, typed built-in/container literals, declared pure calls, `old`/`result`, safe builtins) with fail-closed unsupported diagnostics and no `eval`/`exec`.
- Loop invariants/variants, recursion measures, methods/classes/class invariants, dataclass/struct return fields, typed result ascriptions and field access in the grammar; adapter capability descriptors and v2 feature gates with explicit unsupported results instead of proved claims.
- Nagini and Touchstone v2 lowering for their supported fragments, explicit capability limits for CrossHair/ESBMC/mock, expanded 37-case deterministic stub corpus and measured real backend matrix evidence.
- Ordered multi-prover orchestration: named backend candidate lists in config, repeated CLI `--backend`, target `backend`/`backends` options, deterministic bounded concurrency (`max_parallel`), fail-closed aggregation with conflict diagnostics, per-candidate attempts in JSON/human/SARIF and proved-only per-candidate cache.
- Explainable verification reports: adapter diagnostic source locations and optional witness/details fields, detailed per-obligation report, TTY-gated 8-color output with `NO_COLOR`/`FORCE_COLOR`/`--color auto|always|never`, 40/80/120-column ASCII layout, actionable hints and deterministic cache/spawn counters.
- pytest-like default CLI and human report: bare `pyprove` defaults to `verify . --all`, `pyprove [PATH]` and verify options work without a subcommand, default `human` output shows proof-session progress symbols, failures, sections and final status counts, while `--format detailed` preserves the detailed report and JSON/SARIF stay deterministic and color-free.
- Documentation, README and measured incremental Nagini cache example (`examples/incremental`) with cold/warm timing artifact and explicit clarifications for verify scope, never updating tests, `--fresh` vs `--no-cache`, named backend IDs and rejection of numeric slot tables.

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
