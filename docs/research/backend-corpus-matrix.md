# Backend corpus matrix (2026-12-31)

## Reproduction environment

- Date (fixed): 2026-12-31.
- Host: Linux x86_64 reference host, Python 3.13.13, uv 0.11.17.
- Fixed run environment: `PYTHONHASHSEED=0`, `TZ=UTC`, `LC_ALL=C.UTF-8`.
- Pinned development backends: CrossHair 0.0.119, ESBMC 9.0.2, Touchstone
  1.62.0 and Nagini 1.3.1 (isolated `uv tool` with its own Z3).
- Command: `uv run python scripts/run_backend_corpus.py --real`.
- Corpus: 15 cases in `tests/fixtures/backends/corpus/corpus.json`
  (`pydbc.backend-corpus.v1`), 4 backends, 2 runs per case = 120
  observations.
- Runner options: fixed per-backend commands, options and timeouts recorded
  in `artifacts/backend-corpus/timings.json`; each fixture is copied into an
  isolated temporary project and verified fresh through the `pydbc-mcp`
  `verify` tool, which invokes the real CLI.

Artifacts:

- `artifacts/backend-corpus/matrix.json`: deterministic status matrix,
  classifications, stable diagnostic codes, bounds/scope fields and
  CPython replay results. Volatile backend timings are excluded from its
  stability signature.
- `artifacts/backend-corpus/timings.json`: host-dependent per-observation
  timings and raw sanitized diagnostics, tool versions and configuration.
- `artifacts/backend-corpus/mcp-transcript.jsonl`: MCP JSON-RPC transcript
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
| `positive_old` | positive | `unknown` | `bounded_proved` | `unsupported` | `proved` |
| `positive_division` | positive | `unknown` | `bounded_proved` | `unsupported` | `unsupported` |
| `positive_modulo` | positive | `unknown` | `bounded_proved` | `unsupported` | `unsupported` |
| `positive_float` | positive | `unknown` | `bounded_proved` | `unsupported` | `unsupported` |
| `positive_string` | positive | `unknown` | `unsupported` | `unsupported` | `unsupported` |
| `positive_bool` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_abs` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_min_max` | positive | `unknown` | `bounded_proved` | `proved` | `unsupported` |
| `negative_bad` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_under` | negative | `failed` | `failed` | `failed` | `failed` |
| `out_of_subset_loop` | out_of_subset | `unsupported` | `unsupported` | `unsupported` | `unsupported` |
| `out_of_subset_import` | out_of_subset | `unsupported` | `unsupported` | `unsupported` | `unsupported` |

## Invariants and replay evidence

From `artifacts/backend-corpus/matrix.json`:

- Classifications mismatching the invariant classifier: 0.
- Forbidden `proved` results: 0. CrossHair and ESBMC never returned
  `proved`; negative and out-of-subset cases never returned `proved` or
  `bounded_proved`.
- Touchstone and Nagini returned `proved` only on the narrow cases listed
  in the matrix and only with complete declared guarantee scope.
- Manifest CPython witnesses checked: 2 (`negative_bad` with `x=0` and
  `negative_under` with `x=1`); invalid replays: 0.
- Diagnostic counterexamples parsed and replayed in CPython: CrossHair and
  Touchstone each supplied complete assignments for both negative cases and
  all 4 replays were valid counterexamples; invalid diagnostic replays: 0.
- Unstable statuses across the two runs: 0; unstable deterministic
  observations: 0; `matrix_stable: true`.

## Observed timings (host-dependent)

The two complete corpus runs took 380.76 s and 329.21 s wall time (709.97 s
total), each below the 900 s (15 minute) per-run threshold. Values below are
sums/maxima over the 30 observations per backend across both runs; raw data
is in `timings.json` and must not be compared as portable performance:

| Backend | Observations | Sum (s) | Max case (s) |
| --- | --- | --- | --- |
| CrossHair | 30 | 19.81 | 1.25 |
| ESBMC | 30 | 235.04 | 24.16 |
| Touchstone | 30 | 16.60 | 1.52 |
| Nagini | 30 | 438.45 | 56.05 |

ESBMC pays process startup and SMT encoding per invocation; Nagini pays
Java/Silicon startup per invoked case (excluded cases return immediately
with adapter diagnostics). Configured per-case timeouts map to `unknown`
(adapter timeout) or `error` (outer adapter timeout) in the core protocol,
never to `proved`.

## Triage notes

- CrossHair: 11 `unknown` positives with `CROSSHAIR-NO-COUNTEREXAMPLE`
  (a clean falsifier run is not a proof), 2 `failed` negatives with
  `CROSSHAIR-COUNTEREXAMPLE` and replayable assignments, and 2 core
  `PYDBC-UNSUPPORTED` loop/import cases. Never `proved`.
- ESBMC: 10 `bounded_proved` positives with `bounds={unwind: 2,
  integer_ir: true}`, 2 `failed` negatives with
  `ESBMC-COUNTEREXAMPLE` (its output does not provide a parameter
  assignment to replay, so only the manifest witness replay applies), and 3
  `unsupported` cases. `positive_string` is rejected by ESBMC with
  `--enforce-contract` because the contract clause uses `strcmp`, which
  cannot be named outside the function body; the adapter maps this to
  `ESBMC-UNSUPPORTED`. Never `proved`.
- Touchstone: 6 `proved` positives (baseline, branches, multi-clause,
  boolean, `abs` and `min`/`max`). Deliberate scope exclusions return
  `unsupported`: `positive_old` (`TOUCHSTONE-TRANSLATE`),
  division/modulo (`TOUCHSTONE-ARITHMETIC`), floats
  (`TOUCHSTONE-FLOAT`) and strings (`TOUCHSTONE-STRING`). The 2 negatives
  are `failed` with `TOUCHSTONE-REFUTED` and parsed assignments replayed
  in CPython; loop/import are core `unsupported`.
- Nagini: 6 `proved` positives (baseline, branches, multi-clause,
  `old(...)`, boolean, `abs`). Deliberate scope exclusions return
  `unsupported`: division/modulo (`NAGINI-ARITHMETIC`), floats
  (`NAGINI-FLOAT`), strings (`NAGINI-STRING`) and `min`/`max`
  (`NAGINI-BUILTIN`). The 2 negatives are `failed` with
  `NAGINI-FAILED` (the backend emits no complete counterexample assignment;
  manifest witnesses still replay in CPython); loop/import are core
  `unsupported`.
- Follow-up triage: exploratory runs before item-903 showed Touchstone
  returning `proved` for division/modulo, floats and strings, contrary to
  the corpus contract. The Touchstone adapter was narrowed to reject those
  constructs with explicit `unsupported` diagnostics before the final
  matrix; Nagini was similarly confirmed narrow and its `min`/`max`
  exclusion was added after observing solver stalls near the 120 s timeout.
  No mismatch or forbidden `proved` remains in the recorded matrix, so no
  unresolved adapter mismatch is hidden; re-enabling any excluded construct
  requires a separate evidence-backed change.

## Limitations

This matrix verifies adapter translation, status honesty and CPython
counterexample replay on a small explicit corpus. It does not prove the
soundness of CrossHair, ESBMC, Touchstone or Nagini beyond their declared
models, and it is a development verification run, not part of the hermetic
default test suite. See `docs/backends.md` and
`docs/research/backend-bakeoff.md` for adapter scope and pinned tool
rationale.
