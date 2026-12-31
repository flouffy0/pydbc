# Backend corpus matrix (2026-12-31)

## Reproduction environment

- Date (fixed): 2026-12-31.
- Host: Linux x86_64 reference host, Python 3.13.13, uv 0.11.17.
- Fixed run environment: `PYTHONHASHSEED=0`, `TZ=UTC`, `LC_ALL=C.UTF-8`.
- Pinned development backends: CrossHair 0.0.119, ESBMC 9.0.2, Touchstone
  1.62.0 and Nagini 1.3.1 (isolated `uv tool` with its own Z3).
- Command: `uv run python scripts/run_backend_corpus.py --real`.
- Corpus: 25 cases in `tests/fixtures/backends/corpus/corpus.json`
  (`pyprove.backend-corpus.v1`), 4 backends, 2 runs per case = 200
  observations.
- Runner options: fixed per-backend commands, options and timeouts recorded
  in `artifacts/backend-corpus/timings.json`; each fixture is copied into an
  isolated temporary project and verified fresh through the direct
  `python -m pyprove verify` CLI command (ADR-011; no MCP wrapper).
- Proved-scope changes are evidence-gated by ADR-010 (v0.3) and ADR-012
  (v0.4) and recorded in `docs/v0-3-coverage.md` and
  `docs/v0-4-coverage.md`.

Artifacts:

- `artifacts/backend-corpus/matrix.json`: deterministic status matrix,
  classifications, stable diagnostic codes, bounds/scope fields and
  CPython replay results. Volatile backend timings are excluded from its
  stability signature.
- `artifacts/backend-corpus/timings.json`: host-dependent per-observation
  timings and raw sanitized diagnostics, tool versions and configuration.
- `artifacts/backend-corpus/cli-transcript.jsonl`: direct CLI transcript
  with temporary paths sanitized.
- `artifacts/backend-corpus/report.md`: generated summary.
- `artifacts/backend-corpus/stub-matrix.json`: hermetic stub-mode sample
  (not a proof run).

## Observed status matrix

Every row was identical across both runs. Status values are the verdicts
reported by `pyprove` for the fixture obligation.

| Case | Kind | CrossHair | ESBMC | Touchstone | Nagini |
| --- | --- | --- | --- | --- | --- |
| `positive_double` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_branches` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_multi_clause` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_old` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_division` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_modulo` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_float` | positive | `unknown` | `bounded_proved` | `proved` | `unsupported` |
| `positive_string` | positive | `unknown` | `unsupported` | `unsupported` | `unsupported` |
| `positive_bool` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_abs` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_min_max` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_min_max_arity3` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_floor_negative_dividend` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_modulo_negative_dividend` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_negative_divisor` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_modulo_negative_divisor` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `negative_bad` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_under` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_old` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_float` | negative | `failed` | `failed` | `failed` | `unsupported` |
| `negative_negative_divisor` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_modulo_negative_divisor` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_min_max_arity3` | negative | `failed` | `failed` | `failed` | `failed` |
| `out_of_subset_loop` | out_of_subset | `unsupported` | `unsupported` | `unsupported` | `unsupported` |
| `out_of_subset_import` | out_of_subset | `unsupported` | `unsupported` | `unsupported` | `unsupported` |

## Invariants and replay evidence

From `artifacts/backend-corpus/matrix.json`:

- Classifications mismatching the invariant classifier: 0.
- Forbidden `proved` results: 0. CrossHair and ESBMC never returned
  `proved`; negative and out-of-subset cases never returned `proved` or
  `bounded_proved`.
- Touchstone returned `proved` on 15 of 16 positive cases (all except the
  deliberately excluded string case) and Nagini on 14 of 16 (all except
  float and string); every proved result carried complete declared guarantee
  scope.
- Manifest CPython witnesses checked: 7 (`negative_bad` x=0,
  `negative_under` x=1, `negative_old` x=0, `negative_float` x=0.0,
  `negative_negative_divisor` x=7, `negative_modulo_negative_divisor` x=7
  and `negative_min_max_arity3` x=0,y=0); invalid replays: 0.
- Diagnostic counterexamples parsed and replayed in CPython: CrossHair
  supplied complete assignments for all 7 negative cases and Touchstone for
  6; all 13 replays were valid counterexamples; invalid diagnostic replays:
  0.
- Unstable statuses across the two runs: 0; unstable deterministic
  observations: 0; `matrix_stable: true`.

## Observed timings (host-dependent)

The two complete corpus runs took 464.37 s and 590.35 s wall time
(1054.72 s total), each below the 900 s (15 minute) per-run threshold.
Values below are sums/maxima over the 50 observations per backend across both
runs; raw data is in `timings.json` and must not be compared as portable
performance:

| Backend | Observations | Sum (s) | Max case (s) |
| --- | --- | --- | --- |
| CrossHair | 50 | 26.61 | 0.75 |
| ESBMC | 50 | 226.49 | 7.21 |
| Touchstone | 50 | 23.02 | 0.70 |
| Nagini | 50 | 778.46 | 24.46 |

ESBMC pays process startup and SMT encoding per invocation; Nagini pays
Java/Silicon startup per invoked case (excluded cases return immediately
with adapter diagnostics). Configured per-case timeouts map to `unknown`
(adapter timeout) or `error` (outer adapter timeout) in the core protocol,
never to `proved`.

## Triage notes

- CrossHair: 16 `unknown` positives with `CROSSHAIR-NO-COUNTEREXAMPLE`
  (a clean falsifier run is not a proof), 7 `failed` negatives with
  `CROSSHAIR-COUNTEREXAMPLE` and replayable assignments, and 2 core
  `PYPROVE-UNSUPPORTED` loop/import cases. Never `proved`.
- ESBMC: 15 `bounded_proved` positives with `bounds={unwind: 2,
  integer_ir: true}`, 7 `failed` negatives with
  `ESBMC-COUNTEREXAMPLE` (its output does not provide a parameter
  assignment to replay, so only the manifest witness replay applies), and 3
  `unsupported` cases (positive string plus loop/import). Never `proved`.
- Touchstone: 15 `proved` positives (all positive cases except
  `positive_string`, which returns `TOUCHSTONE-STRING`); 7 negatives are
  `failed` with `TOUCHSTONE-REFUTED` (6 complete assignments replayed in
  CPython; the negative float refutation exposed no complete assignment);
  loop/import are core `unsupported`.
- Nagini: 14 `proved` positives (all except `positive_float` with
  `NAGINI-FLOAT` and `positive_string` with `NAGINI-STRING`); 6 negatives
  are `failed` with `NAGINI-FAILED`, `negative_float` is `unsupported`
  with `NAGINI-FLOAT`, and loop/import are core `unsupported`.
- Nagini lowering (v0.4, ADR-012): `positive_min_max_arity3` and
  `positive_negative_divisor` / `positive_modulo_negative_divisor` prove
  under Nagini because the harness rewrites multi-argument integer min/max
  to nested binary calls and negative integer literal divisors to exact
  positive-divisor expressions; the matching `negative_min_max_arity3`,
  `negative_negative_divisor` and `negative_modulo_negative_divisor` cases
  are failed, not proved. Direct probes had shown Nagini rejecting
  three-argument min/max and unsound with divisor -2; floats and true
  division still failed probes and remain excluded.

## Limitations

This matrix verifies adapter translation, status honesty and CPython
counterexample replay on a small explicit corpus. It does not prove the
soundness of CrossHair, ESBMC, Touchstone or Nagini beyond their declared
models, and it is a development verification run, not part of the hermetic
default test suite. See `docs/backends.md` and
`docs/research/backend-bakeoff.md` for adapter scope and pinned tool
rationale.
