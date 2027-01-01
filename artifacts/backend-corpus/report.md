# Backend corpus report

- Mode: real
- Corpus: pyprove.backend-corpus.v1 (37 cases)
- Backends: crosshair, esbmc, touchstone, nagini
- Runs per case: 2
- Environment: PYTHONHASHSEED=0, TZ=UTC, LC_ALL=C.UTF-8, Python 3.13.13
- Tool versions: crosshair=0.0.119, esbmc=9.0.2, touchstone=1.62.0, nagini=1.3.1

## Status matrix

| Case | Kind | crosshair | esbmc | touchstone | nagini |
| --- | --- | --- | --- | --- | --- |
| positive_double | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_branches | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_multi_clause | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_old | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_division | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_modulo | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_float | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | unsupported (ok) |
| positive_string | positive | unknown (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| positive_bool | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_abs | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_min_max | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_min_max_arity3 | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_floor_negative_dividend | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_modulo_negative_dividend | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_negative_divisor | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_modulo_negative_divisor | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_variable_divisor_floor | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_variable_divisor_modulo | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| negative_bad | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_under | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_old | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_float | negative | failed (ok) | failed (ok) | failed (ok) | unsupported (ok) |
| negative_negative_divisor | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_modulo_negative_divisor | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_variable_divisor_floor | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_variable_divisor_modulo | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_min_max_arity3 | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| out_of_subset_loop | out_of_subset | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| out_of_subset_import | out_of_subset | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| v2_typed_result | positive | unknown (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| v2_forall_implies | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | proved (ok) |
| v2_loop_invariant | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | proved (ok) |
| v2_class_method | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| v2_struct_return | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| v2_negative_bad | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| v2_while_variant | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| v2_recursive_variant | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |

## Invariants

- Observations: 296 (37 cases x 4 backends x 2 runs)
- Status mismatches: 0
- Forbidden proved results: 0
- Witnesses checked in CPython: 10
- Invalid witness replays: 0
- Invalid diagnostic counterexample replays: 0
- Unstable statuses across runs: 0
- Unstable full observations across runs: 0
- Passed: True

## Observed timings

- Run wall time: 574.55s, 677.40s
- Total wall time: 1251.95s
- Within per-run wall threshold: True
- Per-observation timings are host-dependent and stored in timings.json.
