# Backend corpus matrix (2026-12-31)

## Reproduction environment

- Date (fixed): 2026-12-31.
- Host: Linux x86_64 reference host, Python 3.13.13, uv 0.11.17.
- Fixed run environment: `PYTHONHASHSEED=0`, `TZ=UTC`, `LC_ALL=C.UTF-8`.
- Pinned development backends: CrossHair 0.0.119, ESBMC 9.0.2, Touchstone
  1.62.0 and Nagini 1.3.1 (isolated `uv tool` with its own Z3).
- Command: `uv run python scripts/run_backend_corpus.py --real`.
- Corpus: 20 cases in `tests/fixtures/backends/corpus/corpus.json`
  (`pydbc.backend-corpus.v1`), 4 backends, 2 runs per case = 160
  observations.
- Runner options: fixed per-backend commands, options and timeouts recorded
  in `artifacts/backend-corpus/timings.json`; each fixture is copied into an
  isolated temporary project and verified fresh through the direct
  `python -m pydbc verify` CLI command (ADR-011; the optional MCP wrapper was
  removed).
- Proved-scope changes are evidence-gated by ADR-010 and recorded in
  `docs/v0-3-coverage.md`.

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
reported by `pydbc` for the fixture obligation.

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
| `positive_floor_negative_dividend` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_modulo_negative_dividend` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_negative_divisor` | positive | `unknown` | `bounded_proved` | `proved` | `unsupported` |
| `negative_bad` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_under` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_old` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_float` | negative | `failed` | `failed` | `failed` | `unsupported` |
| `out_of_subset_loop` | out_of_subset | `unsupported` | `unsupported` | `unsupported` | `unsupported` |
| `out_of_subset_import` | out_of_subset | `unsupported` | `unsupported` | `unsupported` | `unsupported` |

## Invariants and replay evidence

From `artifacts/backend-corpus/matrix.json`:

- Classifications mismatching the invariant classifier: 0.
- Forbidden `proved` results: 0. CrossHair and ESBMC never returned
  `proved`; negative and out-of-subset cases never returned `proved` or
  `bounded_proved`.
- Touchstone returned `proved` on 13 of 14 positive cases (all except the
  deliberately excluded string case) and Nagini on 11 of 14; every proved
  result carried complete declared guarantee scope.
- Manifest CPython witnesses checked: 4 (`negative_bad` with `x=0`,
  `negative_under` with `x=1`, `negative_old` with `x=0` and
  `negative_float` with `x=0.0`); invalid replays: 0.
- Diagnostic counterexamples parsed and replayed in CPython: CrossHair
  supplied complete assignments for all 4 negative cases and Touchstone for
  3; all 7 replays were valid counterexamples; invalid diagnostic replays: 0.
- Unstable statuses across the two runs: 0; unstable deterministic
  observations: 0; `matrix_stable: true`.

## Observed timings (host-dependent)

The two complete corpus runs took 313.50 s and 293.07 s wall time (606.57 s
total), each below the 900 s (15 minute) per-run threshold. Values below are
sums/maxima over the 40 observations per backend across both runs; raw data
is in `timings.json` and must not be compared as portable performance:

| Backend | Observations | Sum (s) | Max case (s) |
| --- | --- | --- | --- |
| CrossHair | 40 | 20.34 | 1.24 |
| ESBMC | 40 | 138.25 | 4.20 |
| Touchstone | 40 | 14.53 | 0.49 |
| Nagini | 40 | 433.38 | 29.64 |

ESBMC pays process startup and SMT encoding per invocation; Nagini pays
Java/Silicon startup per invoked case (excluded cases return immediately
with adapter diagnostics). Configured per-case timeouts map to `unknown`
(adapter timeout) or `error` (outer adapter timeout) in the core protocol,
never to `proved`.

## Triage notes

- CrossHair: 14 `unknown` positives with `CROSSHAIR-NO-COUNTEREXAMPLE`
  (a clean falsifier run is not a proof), 4 `failed` negatives with
  `CROSSHAIR-COUNTEREXAMPLE` and replayable assignments, and 2 core
  `PYDBC-UNSUPPORTED` loop/import cases. Never `proved`.
- ESBMC: 13 `bounded_proved` positives with `bounds={unwind: 2,
  integer_ir: true}`, 4 `failed` negatives with
  `ESBMC-COUNTEREXAMPLE` (its output does not provide a parameter
  assignment to replay, so only the manifest witness replay applies), and 3
  `unsupported` cases (positive string plus loop/import). `positive_string`
  is rejected by ESBMC with `--enforce-contract` because the contract clause
  uses `strcmp`, which cannot be named outside the function body; the
  adapter maps this to `ESBMC-UNSUPPORTED`. Never `proved`.
- Touchstone: 13 `proved` positives (baseline, branches, multi-clause,
  `old(...)`, division, modulo, IEEE-754 float, boolean, `abs`,
  `min`/`max`, floor with negative dividend, modulo with negative dividend
  and negative divisor). `positive_string` is deliberately excluded with
  `TOUCHSTONE-STRING`. All 4 negatives are `failed` with
  `TOUCHSTONE-REFUTED` (3 complete assignments replayed in CPython); the
  negative float refutation did not expose a complete assignment. Loop/import
  are core `unsupported`.
- Nagini: 11 `proved` positives (baseline, branches, multi-clause,
  `old(...)`, positive-divisor division and modulo, boolean, `abs`,
  two-integer `min`/`max`, floor with negative dividend and modulo with
  negative dividend). Explicit `unsupported` diagnostics:
  `positive_float` (`NAGINI-FLOAT`), `positive_string`
  (`NAGINI-STRING`), `positive_negative_divisor`
  (`NAGINI-ARITHMETIC`) and `negative_float` (`NAGINI-FLOAT`); loop/import
  are core `unsupported`. Three negatives are `failed` with
  `NAGINI-FAILED` (no complete counterexample assignment; manifest witnesses
  still replay in CPython).
- Follow-up triage (v0.3, ADR-010): Touchstone 1.62.0 documents a Rocq-proved
  core for `old(...)`, exact floor/modulo and IEEE-754 floats, confirmed by
  positive and negative probes; its string alphabet is limited to
  U+0000..U+2FFFF, so strings stay excluded. Nagini 1.3.1 issue 327 confirms
  the negative-divisor soundness bug (a false postcondition was proved in a
  probe), so the adapter allows `//`/`%` only with a positive integer
  literal divisor and two-argument integer `min`/`max`; false divisor and
  float contracts are rejected or unsupported. No mismatch or forbidden
  `proved` remains in the recorded matrix; re-enabling any remaining excluded
  construct requires a new evidence-backed change.

## Limitations

This matrix verifies adapter translation, status honesty and CPython
counterexample replay on a small explicit corpus. It does not prove the
soundness of CrossHair, ESBMC, Touchstone or Nagini beyond their declared
models, and it is a development verification run, not part of the hermetic
default test suite. See `docs/backends.md` and
`docs/research/backend-bakeoff.md` for adapter scope and pinned tool
rationale.
