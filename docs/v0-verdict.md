# pydbc v0.2 owner verdict brief

- Date: 2026-12-31
- Status: accepted as experimental by the owner on 2026-12-31 (item-805)
- Repository: `~/workspace/experimental/pydbc`
- Evidence snapshot: local commit `5e3d28c`; no remote, no push, no
  publication.
- Purpose: record the E9 evidence and the owner verdict for the experimental
  package, recommended backends, test-retirement workflow, CI scope and
  distribution name.

## Completed implementation

Earlier core work: `40f5e31` (contract extraction and proof orchestration),
`22b2c58` (deterministic preflight and verification artifacts), `5405702`
(real backend harnesses and dev setup).

E9 items 901-906:

- `60d039c` item-901: packaged reference adapters as lazy
  `pydbc-adapter-{mock,crosshair,esbmc,touchstone,nagini}` entry points;
  canonical code under `src/pydbc/adapters/`, compatibility shims under
  `adapters/`.
- `c0fc6e0` item-902: deterministic 15-case backend corpus, invariant
  classifier, CPython witness/diagnostic replay runner, hermetic stub mode,
  narrowed Touchstone/Nagini proved subsets and adapter tests.
- `64dc6ee` item-903: recorded the pinned real-backend matrix and timings,
  verification transcript and triage report.
- `d95ac0c` item-904: pinned development-only installer with version checks,
  ESBMC checksum and isolated Nagini tool environment; reproducible local
  gate including production-install isolation; Z3 isolation documentation.
- `14870b4` item-905: hermetic Python 3.12/3.13 CI workflow and opt-in
  real-backend workflow definitions, explicitly documented as locally/static
  reviewed only.
- `5e3d28c` item-906: review hygiene fixes for the runtime import-isolation
  test and the stale verification report footer.

## Real backend corpus evidence

Command: `uv run python scripts/run_backend_corpus.py --real`.
Environment: fixed `PYTHONHASHSEED=0`, `TZ=UTC`, `LC_ALL=C.UTF-8`;
Python 3.13.13; CrossHair 0.0.119, ESBMC 9.0.2, Touchstone 1.62.0,
Nagini 1.3.1. Corpus: 15 cases x 4 backends x 2 runs = 120 observations,
each fixture copied to an isolated project and exercised through the real
`pydbc verify` command.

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

Invariants: classifications mismatch 0; forbidden `proved` 0; invalid
manifest-witness replays 0 of 2; invalid diagnostic replays 0 of 4 (CrossHair
and Touchstone supplied complete assignments for both negative cases);
unstable statuses 0; unstable observations 0; `matrix_stable: true`.
CrossHair and ESBMC never returned `proved`; negative and out-of-subset
cases never returned `proved` or `bounded_proved`; Touchstone and Nagini
returned `proved` only in their declared narrow complete-scope subsets.

Run wall times were 380.76 s and 329.21 s (709.97 s total), each below the
900 s (15 minute) per-run threshold on the reference host. Per-backend
observation sums across both runs were CrossHair 19.81 s, ESBMC 235.04 s,
Touchstone 16.60 s, Nagini 438.45 s; these are host-dependent and not a
portable performance claim.

Artifacts: `artifacts/backend-corpus/{matrix.json,timings.json,report.md}`,
`cli-transcript.jsonl` and stub sample `stub-matrix.json`; narrative triage
in `docs/research/backend-corpus-matrix.md`; versions and scope rationale
in `docs/backends.md` and `docs/research/backend-bakeoff.md`.

## Production installation and benchmark evidence

- `scripts/check_production_install.py` builds the wheel and installs it
  offline into an isolated venv: only `pydbc` is present, no CrossHair,
  ESBMC, Nagini, Touchstone, cvc5 or Z3 distribution is installed, importing
  `pydbc` loads no `pydbc.adapters` module, and all five adapter entry
  points answer `describe` with their expected ids.
- The local gate `scripts/check-gates.sh` passed: ruff format/check, ty,
  154 pytest tests, benchmark contract test, deterministic verification
  artifacts, wheel/sdist build and production-install isolation check.
- `scripts/install-dev-backends.sh --check` confirmed the pinned versions
  CrossHair 0.0.119, Touchstone 1.62.0, ESBMC 9.0.2 and Nagini 1.3.1.
- `scripts/run_real_backends.py` passed on the two-function fixture:
  CrossHair `double=unknown, bad=failed`; ESBMC
  `double=bounded_proved, bad=failed`; Touchstone and Nagini both
  `double=proved, bad=failed`.

Cache benchmark (`benchmarks/results/cache-benchmark.md`, hermetic mock
adapter; wall times are host-dependent):

| Scenario | wall ms | adapter spawns | fresh | cache | passed |
| --- | ---: | ---: | ---: | ---: | --- |
| `cold_proved_fresh` | 102.00 | 2 | 2 | 0 | True |
| `warm_no_change_proved` | 3.28 | 0 | 0 | 2 | True |
| `body_only_modular_change` | 45.22 | 1 | 1 | 1 | True |
| `contract_change_modular` | 45.71 | 1 | 2 | 0 | True |
| `backend_option_change` | 64.99 | 1 | 2 | 0 | True |
| `unchanged_non_proved` | 43.80 | 1 | 1 | 1 | False |
| `corrupt_cache` | 50.97 | 1 | 2 | 0 | True |

Warm unchanged proved obligations spawn zero adapters and all structural
thresholds pass; non-proved evidence is never reused to skip proof work.

## Rules, retirement and verification evidence

- 12 rules tests cover the protected-module fixture with strict
  `uncontracted=error` and `unproved=error`: proved fixture passes; forced
  unproved emits `PYDBC-RULE-FAILED`; uncontracted code fails; zero-scope
  and zero-obligation gates fail closed; per-status overrides, expiring
  baselines, anti-weakening approvals, vacuity checks and mutation probes
  work.
- Retirement validates a `pydbc.retirement.v1` record requiring test node
  id, obligation ids, proof evidence, vacuity evidence, mutation evidence,
  owner and explicit `approved: true`, and rejects missing evidence or
  unapproved records. There is no delete command; no test has been retired or
  deleted.
- `scripts/run_verification.py` writes deterministic verification artifacts
  under `artifacts/verification/`: cold/warm/change/contract-change JSON,
  protected-rule failure, non-proved cache behavior, SARIF 2.1.0, human
  output, preflight failure and the CLI transcript. The adapter is the
  hermetic mock fixture, not a prover.

## CI evidence and limitations

Two workflow definitions exist: `.github/workflows/ci.yml` (push, PR,
manual; Python 3.12/3.13 matrix; `scripts/check-gates.sh`) and
`.github/workflows/real-backends.yml` (manual and weekly; OpenJDK 27,
pinned installer/check, smoke test, real corpus, artifact upload). YAML was
parsed and references were checked locally. The repository has no git remote
and no push approval, so remote GitHub execution is unverified and no claim of
a successful remote run is made.

## Review findings

- R1, fixed during review in item-906: running `tests/runtime` before
  `tests/backends` in one pytest invocation produced 3 order-dependent
  corpus failures. `test_runtime_import_does_not_pull_orchestrator_or_backends`
  deleted `pydbc.*` entries from `sys.modules` and did not restore them,
  creating duplicate module identities. The test now snapshots and restores
  `sys.modules`; `uv run pytest tests/runtime tests/backends -q` passes.
  This was test isolation leakage, not a production runtime behavior change.
- R2, fixed during review in item-906: the generated verification report
  footer still said real proof backends were not installed and referenced the
  superseded fallback. It now states that the hermetic run uses the mock
  adapter and points to the pinned real corpus matrix; artifacts were
  regenerated.
- R3, accepted limitation: remote GitHub Actions execution is unverified
  because the repository has no remote and no push approval. The owner kept
  the workflow definitions local/static only; the opt-in real-backend
  workflow's runner time, Java 27 setup and Nagini isolated installation
  remain untested on GitHub infrastructure.
- R4, resolved owner decision: the distribution name `pydbc` is occupied on
  PyPI by an abandoned Python 2 package. The owner kept `pydbc` as the
  provisional local package/import name and deferred publication, PEP 541
  transfer and any rename to a separate owner-approved action; ADR-008 is
  accepted as the local-provisional decision. ADR-014 (v0.5) later selects
  the available PyPI distribution name `pydbc-contracts` while preserving
  the `pydbc` import package; this does not change the historical v0.2 record.
- R5, resolved owner decision: the package metadata and build artifacts stay
  at version `0.1.0`; `v0.2` remains the plan milestone label, not a release
  version. Any version bump belongs to a later release plan.
- R6, accepted scope limitation: real proofs remain narrow. CrossHair is a
  falsifier, ESBMC is bounded, Touchstone excludes `old(...)`,
  division/modulo, floats and strings from `proved`, and Nagini excludes
  division/modulo, floats, strings and `min`/`max` from `proved`. Loops,
  imports and dynamic Python are fail-closed `unsupported` in core v0.
  Re-enabling any excluded construct requires new evidence; no unresolved
  adapter mismatch is hidden in the recorded matrix.

## Owner decision record

Status: accepted by the owner on 2026-12-31 (recorded during the item-805
review; R1/R2 were fixed before acceptance).

- Experimental acceptance: accepted as an experimental package; no push, no
  publication and no test deletion.
- Recommended backends: Touchstone as the primary narrow `proved` adapter
  (fastest and supports `min`/`max` in the corpus), Nagini as the secondary
  narrow `proved` adapter (supports `old(...)` but is much slower and
  excludes `min`/`max`), ESBMC for bounded evidence only, CrossHair for
  falsification/counterexamples only, and the mock adapter for hermetic
  tests. None are installed by production `pydbc`.
- Test-retirement workflow: keep the current validate-only workflow requiring
  an owner-approved `pydbc.retirement.v1` record with proof, vacuity evidence,
  mutation evidence and obligation mapping; no automatic deletion, and no
  tests were retired in this milestone.
- CI scope: keep the hermetic Python 3.12/3.13 gate as the required local
  gate; retain the opt-in real-backend workflow definitions as unverified
  until a remote and push are explicitly approved.
- Distribution name and version: keep `pydbc` provisional and local version
  `0.1.0`; defer publication, PEP 541 transfer and any rename.
- Revision requests: none beyond the R1/R2 fixes already completed.

No test deletion, remote creation, push or publication is authorized or
performed by this brief.
