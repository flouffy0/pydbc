# v0.4 Nagini lowering coverage brief (2026-12-31)

## Scope decision (ADR-012)

v0.4 widens the validated Nagini proved fragment only through
semantics-preserving harness lowering. The core, protocol, statuses, strict
gate, cache semantics, production dependencies and Touchstone proved scope
are unchanged. Verification remains CLI-only under ADR-011.

| Nagini input | Harness lowering or gate | Evidence |
| --- | --- | --- |
| `min(a, b, c, ...)` / `max(a, b, c, ...)` with >=2 statically integer-valued args | left-nested binary calls: `min(min(a, b), c)` | 3-argument direct form failed Nagini translation; nested probes proved true contracts and refuted false ones (~10-12 s) |
| `a // -k` with positive integer literal `k` | `(-a) // k` | Python floor identity; probes proved true and failed false contracts |
| `a % -k` with positive integer literal `k` | `a + k * ((-a) // k)` | Python modulo identity; probes proved true and failed false contracts |
| simple-name `v //= -k` / `v %= -k` | equivalent assignment forms above | same identity; simple-name targets only |
| positive integer literal `//`/`%` divisor | unchanged | v0.3 evidence |
| true division, floats, strings, zero/non-literal divisors, 1-arg or non-integer min/max | `unsupported` before tool invocation | real float/true-division probes failed; fail-closed gates |

Lowering applies only in the Nagini harness and rewrites both function bodies
and contract expressions. Allowed expressions are pure and side-effect free,
so the modulo rewrite's repeated left expression preserves Python semantics.

## Real evidence (25 cases x 4 backends x 2 runs)

Command: `PYPROVE_TODAY=2026-12-31 uv run python scripts/run_backend_corpus.py --real`,
executed through the direct `python -m pyprove verify` CLI.

- Corpus: 25 cases, 200 observations, 0 status mismatches, 0 forbidden
  `proved`, 0 invalid witness replays, 0 invalid diagnostic replays, 0
  unstable statuses, 0 unstable observations, `matrix_stable: true`.
- Run wall times: 464.37 s and 590.35 s (both <= 900 s; 1054.72 s total).
- Manifest CPython witnesses: 7 checked; diagnostic replays: 13 valid.
- Touchstone: 15 proved positives, 1 deliberate string exclusion, 7 failed
  negatives. Nagini: 14 proved positives, 2 positive exclusions
  (`positive_float`, `positive_string`), 6 failed negatives and
  `negative_float` unsupported.
- New or updated corpus cases:
  `positive_negative_divisor`, `positive_modulo_negative_divisor`,
  `positive_min_max_arity3`, `negative_negative_divisor`,
  `negative_modulo_negative_divisor` and `negative_min_max_arity3`.
  Both Touchstone and Nagini prove the positive forms and fail the false
  postconditions; CrossHair and ESBMC never return `proved`.
- Artifacts: `artifacts/backend-corpus/{matrix.json,timings.json,report.md,cli-transcript.jsonl}`
  and the narrative `docs/research/backend-corpus-matrix.md`.

Pinned development versions: CrossHair 0.0.119, ESBMC 9.0.2, Touchstone
1.62.0, Nagini 1.3.1 on Python 3.13.13. Timings are host-dependent.

## Soundness rationale and limits

- Nagini 1.3.1 issue 327 documents negative-divisor unsoundness; keeping a
  positive integer literal divisor after exact algebraic rewriting avoids the
  broken path. The rewrite identities hold for all Python integers and were
  checked with real positive and negative probes.
- Multi-argument min/max is lowered to left-nested binary calls on pure
  integer-valued expressions; the adapter still rejects one-argument,
  non-integer, keyword and starred calls.
- The structural gate accepts only integer literal divisors (positive or
  negative) and at least two integer-valued min/max arguments; zero,
  variable, non-literal and true-division divisors, floats and strings stay
  rejected before tool invocation.
- This evidence verifies adapter lowering, status honesty, replay and this
  narrow corpus; it does not establish soundness of the external tools beyond
  their documented models or completeness outside the listed cases.

## Hermetic verification and reproduction

- `uv run pytest tests/adapters/test_harness.py tests/e2e/test_adapters.py -q`
  covers lowering output, fake-tool proved/unsupported outcomes and gate
  rejections.
- `uv run pytest tests/backends/test_corpus_runner.py -q` covers the 25-case
  corpus, expectations and CPython replay.
- `uv run python scripts/run_verification.py` regenerates deterministic CLI
  verification artifacts under `artifacts/verification/`.
- `scripts/check-gates.sh` runs the full hermetic gate; production isolation
  is checked by `uv run python scripts/check_production_install.py`.
- No publication, version bump, remote creation or push is part of v0.4.
