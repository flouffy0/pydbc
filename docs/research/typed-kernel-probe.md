# Typed-kernel backend probe (2027-01-02)

This note records the evidence produced by `scripts/probe_typed_kernels.py` on the
pinned real backends. The machine-readable artifact is
`artifacts/backend-probes/typed-kernels.json` (schema
`pyprove.typed-kernel-probe.v1`). The probe is research evidence, not an
advertised capability claim: ADR-0027 and ADR-0028 require a positive corpus
case plus a negative case before the documented scope changes.

## Reproduction environment

- Host: Linux-7.3.11-arch1-2-x86_64-with-glibc2.44 (x86_64), Python 3.13.13,
  uv environment in the issue worktree (`uv sync --locked`, exit 0).
- Pinned backends: Touchstone 1.62.0 and Nagini 1.3.1; the development
  installer check (`scripts/install-dev-backends.sh --check`) exited 0 with
  `touchstone-prover: 1.62.0` and `nagini: 1.3.1`.
- Fixed environment: `PYTHONHASHSEED=0`, `TZ=UTC`, `LC_ALL=C.UTF-8`,
  `COLUMNS=80`, `NO_COLOR=1`, `PYPROVE_TODAY=2027-01-02`,
  `PYTHONDONTWRITEBYTECODE=1`.
- Isolation: one temporary project per case, backend and repetition with
  `app.py` and a `[tool.pyprove]` configuration; `preflight = false`,
  `cache_dir = ".pyprove/cache"` inside the project, and
  `pyprove verify <project> --backend <backend> --fresh --all --format json`.
- Commands and exit codes:
  - `scripts/install-dev-backends.sh --check` - exit 0.
  - `uv run python scripts/probe_typed_kernels.py --output artifacts/backend-probes/typed-kernels.json` - exit 0.
- Repetitions: two per case and backend (52 observations for
  13 kernels; 1 negative control).

## Method

The script defines each candidate as a v2 `pyprove` target with lazy
`requires`/`ensures`/`invariant`/`variant` clauses. For every observation it
parses the JSON obligation and records the final status and the diagnostic
codes and messages. The artifact adds:

- `blocker_stage`: one of
  - `core_gate`: the core feature gate or extraction stopped before an
    adapter was asked (`PYPROVE-UNSUPPORTED*`, `PYPROVE-EXTRACT*`);
  - `adapter_precheck`: the adapter rejected the obligation before invoking
    the tool (string/arithmetic/builtin/environment/termination/config checks);
  - `backend_translation`: the adapter harness translation failed, or the raw
    tool reported that it could not translate or model the property;
  - `backend_result`: the pinned tool ran and returned proved, refuted or
    unknown (including a timeout or output error).
- `raw_backend_provable`: true only when the pinned tool itself claimed a
  proof. That includes the final `proved` status and a Touchstone raw PROVED
  that the adapter downgraded to `unknown` for incomplete termination or
  environment scope. A gate or precheck that never invoked the tool records
  false.
- `stable_across_runs` and `statuses`: the two repetitions must agree on
  status, stage, diagnostic codes and `raw_backend_provable`.
- `backend_version`, `adapter_version`, `repetitions` and the per-run evidence
  list.

The JSON contains no wall-clock value. Host wall times are printed by the
script and are recorded only in this note.

## Observed results

Each cell is `status / blocker_stage / raw_backend_provable`.

| Kernel | Kind | Touchstone | Nagini |
| --- | --- | --- | --- |
| clamp_bounds | positive | proved / backend_result / true | proved / backend_result / true |
| guarded_floor_div | positive | proved / backend_result / true | proved / backend_result / true |
| bool_decision | positive | proved / backend_result / true | proved / backend_result / true |
| abs_diff_branch | positive | proved / backend_result / true | proved / backend_result / true |
| finite_for_sum | positive | unsupported / core_gate / false | failed / backend_result / false |
| list_first_len | positive | unknown / backend_translation / false | failed / backend_result / false |
| list_len_positive | positive | proved / backend_result / true | failed / backend_result / false |
| string_len_compare | positive | unsupported / adapter_precheck / false | unsupported / adapter_precheck / false |
| optional_default | positive | unknown / backend_translation / false | proved / backend_result / true |
| dataclass_result | positive | unsupported / core_gate / false | unsupported / core_gate / false |
| class_method_add | positive | unsupported / core_gate / false | unsupported / core_gate / false |
| list_sum_loop | positive | unsupported / core_gate / false | unsupported / core_gate / false |
| abs_diff_negative | negative | failed / backend_result / false | failed / backend_result / false |

The matrix is stable across both repetitions: 0 unstable case/backend pairs,
0 forbidden proved results, 0 error observations, and 52 observations in total
(13 kernels x 2 backends x 2 repetitions). Both adapter versions were 0.1.0.

## What the probe found

### Scalar kernels proved by both backends

`clamp_bounds`, `guarded_floor_div`, `bool_decision` and `abs_diff_branch`
were proved by both pinned backends. These are realistic shapes of the
documented scalar fragment, not new capability beyond the existing corpus.

### New non-scalar proved shapes

- `list_len_positive` (`list[int]` parameter, `result == len(values) + 1`):
  Touchstone proved it and reported raw backend provable true. Nagini failed
  because its harness does not establish the permission precondition of
  `len`.
- `optional_default` (`int | None` parameter with an `is None` branch):
  Nagini proved it and reported raw backend provable true. Touchstone
  returned `unknown` with `TOUCHSTONE-UNKNOWN` "comparison of an unmodeled
  value", classified as `backend_translation`.

Both shapes are outside the current advertised scope sentences in
`docs/backends.md` (loop-free scalar functions for Touchstone;
structs/methods/pure calls excluded for Nagini), so they are probe evidence
only. ADR-0028 requires a positive and a negative corpus case before a scope
or README claim changes.

### Blocked non-scalar patterns

- `list_first_len`: Touchstone `unknown` at `backend_translation` ("could not
  translate the property: subscript of a non-string value"); Nagini `failed`
  ("precondition of function len might not hold ... insufficient permission").
  Neither backend proved list indexing.
- `string_len_compare`: both `unsupported` at `adapter_precheck` with the
  string exclusion diagnostics.
- `dataclass_result` and `class_method_add`: both `unsupported` at
  `core_gate` for structs/field access and methods/classes/class invariants.
- `list_sum_loop`: both `unsupported` at `core_gate`; Touchstone lacks loops,
  invariants, quantifiers and variants, and Nagini lacks variants.
- `finite_for_sum`: Touchstone `core_gate` (loops/invariants); Nagini
  `failed` because the closed-form invariant
  `total == i * (i + 1) // 2` was not preserved by its lowering. The simpler
  `v2_loop_invariant` corpus case remains the only proved loop shape.

### Negative control

`abs_diff_negative` (`ensures result < 0`) was refuted by both: Touchstone
reported `TOUCHSTONE-REFUTED` with `x=0, y=0`; Nagini reported
`NAGINI-FAILED` with the postcondition `Result() < 0` not holding. No backend
returned `proved`, so `forbidden_proved` is 0.

## Timings

Host wall-clock observations from the probe stdout (not stored in the JSON):

| Measurement | Time |
| --- | --- |
| Touchstone total, both repetitions | 58.44 s |
| Nagini total, both repetitions | 904.93 s |
| Repetition 0 total | 636.15 s |
| Repetition 1 total | 327.25 s |

Both repetitions stayed below the 900 s per-run budget. Nagini dominates the
cost: the `len`-permission failures for `list_first_len` and
`list_len_positive` and the loop-invariant failure for `finite_for_sum` each
spend roughly 40-50 s in Silicon; a cold JVM start adds to the first
repetition.

## Consequences for the typed-kernel corpus (item-2353)

- Select `list_len_positive` for Touchstone and `optional_default` for Nagini
  as the two non-scalar candidates with actual `proved` evidence. Add a
  negative pair for each and set expected statuses exactly as recorded here:
  Touchstone `proved` / Nagini `failed` for the list length kernel, and
  Touchstone `unknown` (`backend_translation`) / Nagini `proved` for the
  optional kernel.
- Do not add `list_first_len`, `finite_for_sum` or `list_sum_loop` as proved
  cases. A positive corpus case cannot carry `failed` as its expected status,
  so these need a different kind or a lowering fix, and that is outside this
  probe.
- Keep the negative control shape in mind: every new positive corpus case
  needs a witness-backed negative case that both pinned backends refuse to
  prove.
- Do not change `docs/backends.md` or the README on the strength of this
  probe alone; the corpus cases and the regenerated matrix are the evidence
  gate.

## Reproducibility notes

- The JSON artifact is written deterministically (sorted keys, no timestamps,
  no durations); Nagini's "Verification took N seconds" text is normalized to
  "Verification took <duration>." before it is stored.
- Raw probe stdout for this run: `/tmp/opencode/probe-final.log` on the probe
  host (exit 0). It contains host paths and is not checked in.
- The negative control is the only case with `forbid_proved`; a `proved`
  result for it would fail the probe with a non-zero exit code.
