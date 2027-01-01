# Backend corpus matrix v2 (2027-01-01)

## Reproduction environment

- Host: Linux-7.3.11-arch1-2-x86_64-with-glibc2.44 (x86_64), Python 3.13.13.
- Fixed environment: `PYTHONHASHSEED=0`, `TZ=UTC`, `LC_ALL=C.UTF-8`, isolated `TMPDIR`.
- Pinned backends: crosshair 0.0.119, esbmc 9.0.2, nagini 1.3.1, touchstone 1.62.0.
- Command: `uv run python scripts/run_backend_corpus.py --real`.
- Corpus: 37 cases in `tests/fixtures/backends/corpus/corpus.json` (schema
  `pyprove.backend-corpus.v1`), 4 backends, 2 runs per case =
  296 observations.
- Wall times: 574.55 s, 677.40 s; total 1251.95 s; `within_wall_threshold: true`.

Artifacts: `artifacts/backend-corpus/matrix.json`,
`artifacts/backend-corpus/timings.json`, `artifacts/backend-corpus/cli-transcript.jsonl`,
`artifacts/backend-corpus/report.md` and `artifacts/backend-corpus/stub-matrix.json`.

## Observed status matrix

| Case | Kind | crosshair | esbmc | touchstone | nagini |
| --- | --- | --- | --- | --- | --- |
| `negative_bad` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_float` | negative | `failed` | `failed` | `failed` | `unsupported` |
| `negative_min_max_arity3` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_modulo_negative_divisor` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_negative_divisor` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_old` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_under` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_variable_divisor_floor` | negative | `failed` | `failed` | `failed` | `failed` |
| `negative_variable_divisor_modulo` | negative | `failed` | `failed` | `failed` | `failed` |
| `out_of_subset_import` | out_of_subset | `unsupported` | `unsupported` | `unsupported` | `unsupported` |
| `out_of_subset_loop` | out_of_subset | `unsupported` | `unsupported` | `unsupported` | `unsupported` |
| `positive_abs` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_bool` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_branches` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_division` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_double` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_float` | positive | `unknown` | `bounded_proved` | `proved` | `unsupported` |
| `positive_floor_negative_dividend` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_min_max` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_min_max_arity3` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_modulo` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_modulo_negative_dividend` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_modulo_negative_divisor` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_multi_clause` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_negative_divisor` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_old` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_string` | positive | `unknown` | `unsupported` | `unsupported` | `unsupported` |
| `positive_variable_divisor_floor` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `positive_variable_divisor_modulo` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `v2_class_method` | positive | `unsupported` | `unsupported` | `unsupported` | `unsupported` |
| `v2_forall_implies` | positive | `unsupported` | `unsupported` | `unsupported` | `proved` |
| `v2_loop_invariant` | positive | `unsupported` | `unsupported` | `unsupported` | `proved` |
| `v2_negative_bad` | negative | `failed` | `failed` | `failed` | `failed` |
| `v2_recursive_variant` | positive | `unsupported` | `unsupported` | `unsupported` | `unsupported` |
| `v2_struct_return` | positive | `unsupported` | `unsupported` | `unsupported` | `unsupported` |
| `v2_typed_result` | positive | `unknown` | `bounded_proved` | `proved` | `proved` |
| `v2_while_variant` | positive | `unsupported` | `unsupported` | `unsupported` | `unsupported` |

## Invariants

- Classification mismatches: 0.
- Forbidden `proved`: 0.
- Invalid witness replays: 0.
- Invalid diagnostic replays: 0.
- Unstable statuses: 0; unstable observations: 0.
- Matrix stable: `true`.

Evidence covers only the declared narrow corpus and pinned development
backends; it is not an external-tool soundness claim.
