# v0.6 guarded variable divisor coverage brief (2026-12-31)

## Scope decision (ADR-015)

v0.6 widens the validated Nagini proved fragment only for floor division and
modulo by a variable integer divisor whose positivity is established by a
function-entry contract. The core, protocol, statuses, strict gate, cache
semantics, production dependencies and Touchstone proved scope are unchanged.
Verification remains CLI-only under ADR-011.

| Nagini input | Harness gate or lowering | Evidence |
| --- | --- | --- |
| `x // y` or `x % y` with an `int` parameter `y` proven strictly positive by one `@requires` comparison and never rebound in the body | accepted unchanged (identity); Nagini positive-divisor semantics used under the guard | guarded variable floor/modulo positive cases prove and false postconditions fail under Nagini; unconstrained variable division did not prove |
| guard forms `y > 0`, `y >= 1`, reversed `0 < y` / `1 <= y`, and integer constants `y > c` (c >= 0), `y >= c` (c >= 1) | syntactic single-comparison matcher only | hermetic guard tests cover accepted and rejected shapes |
| unguarded variable divisor, `y >= 0`, `y != 0`, non-integer or `bool` parameter, non-Name expression, rebound parameter, zero literal, true division, floats and strings | `unsupported` diagnostic before tool invocation | fail-closed harness and adapter tests; real corpus negatives never prove |
| positive or negative integer literal `//`/`%` divisors | unchanged v0.3/v0.4 literal policy (negative literals still lowered exactly) | existing prose and real corpus cases remain proved/failed as before |

The target parameter must have no `Store` or `Del` binding anywhere in the
target function body: plain or augmented assignment, walrus, comprehension
target, nested function/class/import/exception binding, and `del` all
conservatively reject the guard. The variable divisor expression is never
rewritten; only Nagini's own positive-divisor semantics are relied upon, and
only after the entry precondition proves strict positivity.

## Real evidence (29 cases x 4 backends x 2 runs)

Command: `PYPROVE_TODAY=2026-12-31 uv run python scripts/run_backend_corpus.py --real`,
executed through the direct `python -m pyprove verify` CLI.

- Corpus: 29 cases, 232 observations, 0 status mismatches, 0 forbidden
  `proved`, 0 invalid witness replays, 0 invalid diagnostic replays, 0
  unstable statuses, 0 unstable observations, `matrix_stable: true`.
- Run wall times: 551.02 s and 578.24 s (both <= 900 s; 1129.26 s total).
- Manifest CPython witnesses: 9 checked; diagnostic replays:
  17 valid.
- Touchstone: 17 proved positives, 1 deliberate string
  exclusion, 9 failed negatives. Nagini: 16 proved
  positives, 2 positive exclusions (float and string), 8 `failed`, 1 `unsupported`.
- New v0.6 corpus cases: `positive_variable_divisor_floor`,
  `positive_variable_divisor_modulo`, `negative_variable_divisor_floor` and
  `negative_variable_divisor_modulo`. Both Touchstone and Nagini prove the
  positive forms and fail the false postconditions; CrossHair and ESBMC never
  return `proved`.
- Artifacts: `artifacts/backend-corpus/{matrix.json,timings.json,report.md,cli-transcript.jsonl}`
  and the narrative `docs/research/backend-corpus-matrix.md`.

Pinned development versions: CrossHair 0.0.119, ESBMC 9.0.2, Touchstone
1.62.0, Nagini 1.3.1 on Python 3.13.13. Timings are host-dependent.

## Soundness rationale and limits

- Nagini 1.3.1 issue 327 documents negative-divisor unsoundness; v0.6 keeps
  that path closed by requiring a syntactically recognized entry precondition
  proving `y > 0` (or equivalent) before accepting a variable divisor.
- The guard matcher is deliberately syntax-only: a single comparison between
  one `int` parameter name and an integer literal constant, with boolean
  constants, expressions, compounds, conjunctions/disjunctions, attributes,
  calls and multiple comparisons rejected. It is conservative; widening needs
  fresh positive and negative real probes plus corpus evidence.
- Rebinding analysis is conservative over the target function body so the
  entry precondition remains valid at every body and contract use.
- This evidence verifies adapter gating, status honesty, replay and this narrow
  corpus; it does not establish soundness of external tools beyond their
  documented models or completeness outside the listed cases.

## Hermetic verification and reproduction

- `uv run pytest tests/adapters/test_harness.py tests/e2e/test_adapters.py -q`
  covers guard acceptance, lowering, fake-tool proved/unsupported outcomes and
  fail-closed rejections.
- `uv run pytest tests/backends/test_corpus_runner.py -q` covers the 29-case
  corpus, expectations, CPython replay and deterministic stub matrix.
- `scripts/check-gates.sh` runs the full hermetic gate; production isolation
  is checked by `uv run python scripts/check_production_install.py`.
- No version bump, main merge, tag or PyPI publication is part of v0.6.
