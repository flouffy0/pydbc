# v0.3 proved coverage evidence brief (2026-12-31)

## Scope decision (ADR-010)

v0.3 expands proved coverage only on segments supported by the pinned tools'
documented semantics and confirmed by positive and negative real probes. The
core, protocol, statuses, strict gate, cache semantics and production
zero-dependency boundary are unchanged. The optional MCP wrapper was removed
under ADR-011; the CLI is the sole verification interface.

| Adapter | Now enabled for `proved` | Still excluded or fail-closed |
| --- | --- | --- |
| Touchstone 1.62.0 | loop-free, non-recursive, closed scalar functions with an ensures clause, `old(param)`, exact `//`/`%`, true division and IEEE-754 floats (`floats: ieee754`) | strings (`TOUCHSTONE-STRING`, Tool alphabet limited to U+0000..U+2FFFF), imports (environment scope incomplete), loops/recursion/unknown calls |
| Nagini 1.3.1 | loop-free, non-recursive, closed scalar functions, `old(...)`, `//`/`%` with a positive integer literal divisor, `min`/`max` with exactly two statically integer-valued arguments | true division, floats, strings, negative/zero/non-literal divisors, other `min`/`max` shapes or non-integer arguments, imports/termination gaps |
| ESBMC 9.0.2 | bounded evidence only | never `proved` |
| CrossHair 0.0.119 | falsification only | never `proved` |

## Real evidence (20 cases x 4 backends x 2 runs)

Command: `PYPROVE_TODAY=2026-12-31 uv run python scripts/run_backend_corpus.py --real`,
executed through the direct `python -m pyprove verify` CLI (no MCP).

- Corpus: 20 cases, 160 observations, 0 status mismatches, 0 forbidden
  `proved`, 0 invalid witness replays, 0 invalid diagnostic replays, 0
  unstable statuses, 0 unstable observations, `matrix_stable: true`.
- Run wall times: 313.50 s and 293.07 s (both <= 900 s; 606.57 s total).
- Manifest CPython witnesses: 4 checked (`negative_bad`, `negative_under`,
  `negative_old`, `negative_float`); diagnostic replays: 7 valid.
- Touchstone: 13 proved positives, 1 deliberate string exclusion, 4 failed
  negatives. Nagini: 11 proved positives, 3 positive exclusions
  (`positive_float`, `positive_string`, `positive_negative_divisor`),
  3 failed negatives and `negative_float` unsupported.
- New corpus boundaries:
  `positive_floor_negative_dividend`,
  `positive_modulo_negative_dividend`, `positive_negative_divisor`,
  `negative_old` and `negative_float`. The negative-divisor case is proved
  by Touchstone and remains `unsupported` for Nagini.
- Artifacts: `artifacts/backend-corpus/{matrix.json,timings.json,report.md,cli-transcript.jsonl}`
  and the narrative `docs/research/backend-corpus-matrix.md`.

Pinned development versions: CrossHair 0.0.119, ESBMC 9.0.2, Touchstone
1.62.0, Nagini 1.3.1 on Python 3.13.13. Timings are host-dependent.

## Soundness rationale and limits

- Touchstone's 1.62.0 trust base documents a Rocq-checked core for `old`,
  exact floor division/modulo and IEEE-754 doubles; real probes proved true
  contracts and refuted false ones in those fragments. Strings stay excluded
  because the modeled alphabet is incomplete for arbitrary Python strings.
- Nagini 1.3.1 issue 327 documents a negative-divisor soundness bug, and a
  local probe reproduced a false `proved` with divisor `-2`. The adapter's
  syntax gate restricts `//`/`%` to positive integer literal divisors and
  restricts `min`/`max` to two integer-valued arguments to avoid rejected
  arities and solver stalls; excluded constructs return `unsupported` before
  tool invocation.
- This evidence verifies adapter gates, status honesty, replay and this
  narrow corpus; it does not establish soundness of the external tools
  beyond their documented models or completeness outside the listed cases.

## Hermetic verification and reproduction

- `uv run pytest tests/adapters/test_harness.py tests/e2e/test_adapters.py -q`
  covers structural gates and positive/negative adapter behavior with fake
  tools.
- `uv run pytest tests/backends/test_corpus_runner.py -q` covers corpus
  expectations and CPython replay.
- `uv run python scripts/run_verification.py` regenerates deterministic CLI
  verification artifacts under `artifacts/verification/`.
- `scripts/check-gates.sh` runs the full hermetic gate; production isolation
  is checked by `uv run python scripts/check_production_install.py`.
- No publication, version bump, remote creation or push is part of v0.3.
