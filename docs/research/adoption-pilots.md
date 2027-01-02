# Adoption pilots: pyprove v2 and CrossHair/assert-contract candidates (2027-01-02)

Research for item-2410. Supersedes item-2401 after ADR-0034 made pyprove v2
the only approved contract frontend. No project or maintainer was contacted
while this file was written. Every candidate was checked on 2027-01-02 by
shallow-cloning the repository, pinning the checkout to one commit, and
searching that checkout; GitHub REST metadata supplied stars, license and
last-push dates. Each claim below carries a permalink at the pinned commit and
an `accessed_at` date.

## Why these projects

pyprove v2 is the only contract frontend. A GitHub code search for
`"@pyprove" language:Python` on 2027-01-02 returned 69 files, all inside
`flouffy0/pyprove`; no external pyprove v2 user was found. Pilot candidates
therefore come from the falsification tier: projects that already use CrossHair
or assertion-based checks on pure typed helpers and could add a few
`@pyprove` v2 clauses to one module. Outreach must not claim that any of them
already uses pyprove.

Fit vocabulary used below:

- `proved`: unbounded evidence from Touchstone or Nagini with a complete
  guarantee scope. Only pure, closed, typed kernels qualify.
- `falsify`: CrossHair-backed mode. A clean run yields `no_counterexample`,
  never `proved`; a witness yields `failed`.
- `v2-annotate`: add `@pyprove` v2 `requires`/`ensures` body clauses to one
  small pure module. No converter from another contract library exists or is
  planned, so this is the only contract-adoption path.
- `assert-baseline`: run CrossHair `--analysis_kind asserts` on existing
  `assert` statements as a before/after comparison. It is not a pyprove
  manifest and never counts as a pyprove verdict.

Readiness at this branch (version 0.2.1, commit `1eda458`):

- Extraction is pyprove v2 only; item-2407 removes external frontend code
  (ADR-0034 accepted).
- `no_counterexample` is defined in the status enum and docs (item-2330), but
  the CrossHair adapter still maps a clean exit to `unknown`, and
  `verify --require` offers only `proved` in this branch. Mapping and gate
  mode are items 2331, 2333 and 2335.
- `pyprove setup` exists in this branch but only validates the touchstone
  backend and writes nothing. Isolated installs are items 2321, 2323 and 2324;
  `--profile` bundles are item 2325.
- Outreach in item-2403 waits for the gates in "Readiness gates" below.

## Summary

| # | Project | Evidence style | License | Last commit | Stars | Realistic mode |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | sipyourdrink-ltd/bernstein | CrossHair `--analysis_kind asserts` in nightly CI | Apache-2.0 | 2027-01-02 | 1233 | falsify, v2-annotate |
| 2 | HypothesisWorks/hypothesis | CrossHair-backed Hypothesis tests | MPL-2.0 | 2026-12-31 | 9504 | falsify, v2-annotate |
| 3 | Oaklight/llm-rosetta | direct CrossHair `analyze_function` test | MIT (source) | 2027-01-02 | 107 | falsify, v2-annotate |
| 4 | astrogilda/tsbootstrap | CrossHair backend property tests | MIT | 2026-12-30 | 98 | falsify, v2-annotate |
| 5 | notatallshaw/nab | CrossHair-backed range property tests | MIT | 2027-01-01 | 34 | falsify, v2-annotate |
| B1 | beartype/beartype | CrossHair integration data and assert | MIT | 2027-01-02 | 3534 | falsify (backup) |
| B2 | pschanely/hypothesis-crosshair | CrossHair provider plugin | MIT | 2026-12-29 | 30 | falsify, review partner |
| B3 | codeflash-ai/codeflash | CrossHair Cover invocation | BSL 1.1 (source-available) | 2026-05-30 | 254 | falsify (backup) |

All rows were accessed on 2027-01-02. GitHub reports `NOASSERTION` for
hypothesis, llm-rosetta and codeflash because their license files add notices;
the per-project sections record what the pinned `LICENSE` file says.

## 1. bernstein (Sip Your Drink Ltd)

| Field | Value |
| --- | --- |
| Repository | https://github.com/sipyourdrink-ltd/bernstein |
| Pinned commit | `c11772e13a14ec517c1b4338a0b9be4e382d7baa` (2027-01-02) |
| Evidence style | CrossHair `check --analysis_kind asserts` on pure security and cluster helpers in a nightly workflow |
| CrossHair command | https://github.com/sipyourdrink-ltd/bernstein/blob/c11772e13a14ec517c1b4338a0b9be4e382d7baa/.github/workflows/nightly-deep-tests.yml#L149 |
| Assert mode | https://github.com/sipyourdrink-ltd/bernstein/blob/c11772e13a14ec517c1b4338a0b9be4e382d7baa/.github/workflows/nightly-deep-tests.yml#L152 |
| Advisory flag | https://github.com/sipyourdrink-ltd/bernstein/blob/c11772e13a14ec517c1b4338a0b9be4e382d7baa/.github/workflows/nightly-deep-tests.yml#L155 (`|| true`) |
| Assert evidence | https://github.com/sipyourdrink-ltd/bernstein/blob/c11772e13a14ec517c1b4338a0b9be4e382d7baa/src/bernstein/core/agents/prompt_cache_locality.py#L345 |
| Dependency declaration | https://github.com/sipyourdrink-ltd/bernstein/blob/c11772e13a14ec517c1b4338a0b9be4e382d7baa/pyproject.toml#L168 |
| License | Apache-2.0 (`LICENSE#L2`) |
| Activity | 1233 stars, last commit 2027-01-02 |
| Contact channel | https://github.com/sipyourdrink-ltd/bernstein/issues |
| accessed_at | 2027-01-02 |

CrossHair usage: the nightly workflow runs `uv run crosshair check` with
`--max_uninteresting_iterations 200`, `--per_condition_timeout 30.0` and
`--analysis_kind asserts` on two helper modules; the step ends with `|| true`,
so failures are advisory.

Why pyprove helps:

- falsify: the pure helper functions already carry assertion contracts and a
  CrossHair job exists; pyprove can add an explicit `no_counterexample`/`failed`
  gate with documented exit codes instead of an advisory step.
- v2-annotate: one helper such as `prompt_cache_locality.py` is a small target
  for a few `@pyprove` v2 clauses and a manifest.
- proved: not realistic for the service package; large runtime dependencies
  and open contexts stay `unsupported` or `uncontracted`. Do not promise
  proved.

Risks: very large, fast-moving repository (1233 stars); the advisory `|| true`
may be intentional, so ask before proposing a blocking gate; self-hosted CI;
Apache-2.0 is compatible with a public case study.
## 2. hypothesis (HypothesisWorks)

| Field | Value |
| --- | --- |
| Repository | https://github.com/HypothesisWorks/hypothesis |
| Pinned commit | `05b86a76d215d78de7d26491847f5f7f2a841fa2` (2026-12-31) |
| Evidence style | Hypothesis property tests with assertions run through the `crosshair` backend |
| Pinned CrossHair deps | https://github.com/HypothesisWorks/hypothesis/blob/05b86a76d215d78de7d26491847f5f7f2a841fa2/requirements/crosshair.txt#L16 (`crosshair-tool==0.0.116`) and #L24 (`hypothesis-crosshair==0.0.33`) |
| Backend evidence | https://github.com/HypothesisWorks/hypothesis/blob/05b86a76d215d78de7d26491847f5f7f2a841fa2/hypothesis/tests/crosshair/test_crosshair.py#L34 |
| Assert evidence | https://github.com/HypothesisWorks/hypothesis/blob/05b86a76d215d78de7d26491847f5f7f2a841fa2/hypothesis/tests/crosshair/test_crosshair.py#L36 |
| CI evidence | https://github.com/HypothesisWorks/hypothesis/blob/05b86a76d215d78de7d26491847f5f7f2a841fa2/hypothesis/tox.ini#L154 |
| License | MPL-2.0 (`LICENSE.txt#L3`; GitHub metadata says `NOASSERTION` because of the custom notice) |
| Activity | 9504 stars, last commit 2026-12-31 |
| Contact channel | https://github.com/HypothesisWorks/hypothesis/issues |
| accessed_at | 2027-01-02 |

CrossHair usage: the pinned requirements install `crosshair-tool` and
`hypothesis-crosshair`; CrossHair tests use `@settings(backend="crosshair")`
and assertion statements such as `assert n != 123456`.

Why pyprove helps:

- falsify: the project already values solver-backed symbolic execution and
  asserts; a pilot can compare an existing CrossHair test target with pyprove's
  honest `failed` witness and `no_counterexample` output.
- v2-annotate: add `@pyprove` v2 clauses to one small, pure internal helper and
  check that the manifest extracts and the falsification gate runs.
- proved: do not promise proved. The core is highly dynamic and many tests rely
  on Python internals outside the proved fragment.

Risks: very large project with limited maintainer bandwidth; MPL-2.0 is
compatible with a case study but code must not be copied into pyprove tests;
they may view pyprove as adjacent to Hypothesis, so ask for one helper and one
command.

## 3. llm-rosetta (Oaklight)

| Field | Value |
| --- | --- |
| Repository | https://github.com/Oaklight/llm-rosetta |
| Pinned commit | `e96fe580f476b3ad77b61844fede84e1162f94f1` (2027-01-02) |
| Evidence style | Direct CrossHair `analyze_function` test over pure path and name helpers with asserts |
| CrossHair import | https://github.com/Oaklight/llm-rosetta/blob/e96fe580f476b3ad77b61844fede84e1162f94f1/tests/test_extensions_symbolic.py#L32 |
| Analysis call | https://github.com/Oaklight/llm-rosetta/blob/e96fe580f476b3ad77b61844fede84e1162f94f1/tests/test_extensions_symbolic.py#L54 |
| Assert evidence | https://github.com/Oaklight/llm-rosetta/blob/e96fe580f476b3ad77b61844fede84e1162f94f1/tests/test_extensions_symbolic.py#L56 |
| Pure helper test | https://github.com/Oaklight/llm-rosetta/blob/e96fe580f476b3ad77b61844fede84e1162f94f1/tests/test_extensions_symbolic.py#L110 |
| Dependency declaration | https://github.com/Oaklight/llm-rosetta/blob/e96fe580f476b3ad77b61844fede84e1162f94f1/packages/llm-rosetta/pyproject.toml#L67 |
| License | MIT for source, tests and docs (`LICENSE#L1`); name and logo marks are brand assets under separate terms (`LICENSE#L5-7`) |
| Activity | 107 stars, last commit 2027-01-02 |
| Contact channel | https://github.com/Oaklight/llm-rosetta/issues |
| accessed_at | 2027-01-02 |

CrossHair usage: the test imports `crosshair.core_and_libs.analyze_function`,
runs it on pure helpers, collects failed messages, and asserts that no
counterexample remains. `test_an_accepted_member_name_stays_inside_the_stage`
also asserts path-safety properties on generated member names.

Why pyprove helps:

- falsify: the pure string and path helper is a direct falsification target
  with existing CrossHair evidence; adding `@pyprove` v2 clauses can produce a
  manifest and `no_counterexample`/`failed` gate result.
- v2-annotate: a small pure helper adapted from
  `test_an_accepted_member_name_stays_inside_the_stage` is enough for a
  one-module pilot.
- proved: unlikely for the gateway; runtime dependencies and API handlers stay
  outside the proved fragment.

Risks: trademark and brand-asset terms are separate from the MIT code license;
very active repository with multiple languages; confirm the license addendum
before any case-study publication.

## 4. tsbootstrap (astrogilda)

| Field | Value |
| --- | --- |
| Repository | https://github.com/astrogilda/tsbootstrap |
| Pinned commit | `e4283dc9effeae50a87df3d091a227331239ef42` (2026-12-30) |
| Evidence style | Hypothesis property tests with `settings(backend="crosshair")` and asserts on a pure integer helper |
| Backend evidence | https://github.com/astrogilda/tsbootstrap/blob/e4283dc9effeae50a87df3d091a227331239ef42/tests/property/test_symbolic.py#L25 |
| Assert evidence | https://github.com/astrogilda/tsbootstrap/blob/e4283dc9effeae50a87df3d091a227331239ef42/tests/property/test_symbolic.py#L33 |
| Dependency declaration | https://github.com/astrogilda/tsbootstrap/blob/e4283dc9effeae50a87df3d091a227331239ef42/pyproject.toml#L132 |
| Test profile docs | https://github.com/astrogilda/tsbootstrap/blob/e4283dc9effeae50a87df3d091a227331239ef42/tests/README.md#L115 |
| License | MIT (`LICENSE#L1`) |
| Activity | 98 stars, last commit 2026-12-30 |
| Contact channel | https://github.com/astrogilda/tsbootstrap/issues |
| accessed_at | 2027-01-02 |

CrossHair usage: `tests/property/test_symbolic.py` skips cleanly if the
CrossHair provider is absent, defines `_SYMBOLIC =
settings(backend="crosshair", max_examples=15, deadline=None)`, and asserts
`_ceil_div(a, b) == math.ceil(a / b)` over integer domains.

Why pyprove helps:

- falsify: `_ceil_div` is a small pure-Python integer helper with boundary
  behavior; it fits a one-helper falsification pilot and may find a witness
  fast if a clause is too strong.
- v2-annotate: add `requires`/`ensures` clauses to `_ceil_div` in a branch or
  local copy and compare the result with the existing property test.
- proved: only a maybe after measured Touchstone evidence; division and
  boundary arithmetic may be outside the current proved fragment, so do not
  promise proved.

Risks: NumPy C code cannot be executed symbolically, so only the small set of
pure-Python helpers is in scope; a narrow target may not justify maintainer
time.

## 5. nab (notatallshaw)

| Field | Value |
| --- | --- |
| Repository | https://github.com/notatallshaw/nab |
| Pinned commit | `51355fac7bda4abdd80a722ff6cd6d79d2b54762` (2027-01-01) |
| Evidence style | CrossHair-backed property tests over range algebra helpers with asserts, opt-in marker |
| Backend evidence | https://github.com/notatallshaw/nab/blob/51355fac7bda4abdd80a722ff6cd6d79d2b54762/nab-resolver/tests/property/test_crosshair_ranges.py#L22 |
| Assert evidence | https://github.com/notatallshaw/nab/blob/51355fac7bda4abdd80a722ff6cd6d79d2b54762/nab-resolver/tests/property/test_crosshair_ranges.py#L62 |
| Dependency declaration | https://github.com/notatallshaw/nab/blob/51355fac7bda4abdd80a722ff6cd6d79d2b54762/pyproject.toml#L114 |
| Marker and selection | https://github.com/notatallshaw/nab/blob/51355fac7bda4abdd80a722ff6cd6d79d2b54762/pyproject.toml#L314 |
| License | MIT (`LICENSE#L1`) |
| Activity | 34 stars, last commit 2027-01-01 |
| Contact channel | https://github.com/notatallshaw/nab/issues |
| accessed_at | 2027-01-02 |

CrossHair usage: `test_crosshair_ranges.py` installs the
`hypothesis_crosshair_provider` backend, marks tests with `pytest.mark.crosshair`,
and asserts range complement, union and membership properties; the project
documents the marker as opt-in and very slow.

Why pyprove helps:

- falsify: the range algebra is pure, closed and assertion-heavy, a strong
  candidate for a `failed` witness or `no_counterexample` verdict.
- v2-annotate: one range helper can receive a few `@pyprove` v2 clauses and
  run through the falsification profile without changing the test suite.
- proved: possible only for small closed range helpers after a checked-in
  corpus case; do not promise proved before measured evidence.

Risks: young project (34 stars, one maintainer); CrossHair tests are opt-in and
slow, so a maintainer may hesitate to gate CI on them; small audience.
## Backup candidates

### B1. beartype (beartype)

| Field | Value |
| --- | --- |
| Repository | https://github.com/beartype/beartype |
| Pinned commit | `432cdcf4458fc573669dc425585f0d6aad70afa0` (2027-01-02) |
| Evidence style | Optional CrossHair integration test data with a docstring postcondition and an assert |
| Dependency declaration | https://github.com/beartype/beartype/blob/432cdcf4458fc573669dc425585f0d6aad70afa0/pyproject.toml#L511 (`crosshair-tool`) |
| Postcondition evidence | https://github.com/beartype/beartype/blob/432cdcf4458fc573669dc425585f0d6aad70afa0/beartype_test/a90_func/data/claw/external/crosshair/data_claw_crosshair.py#L54 |
| Assert evidence | https://github.com/beartype/beartype/blob/432cdcf4458fc573669dc425585f0d6aad70afa0/beartype_test/a90_func/data/claw/external/crosshair/data_claw_crosshair.py#L75 |
| Integration test | https://github.com/beartype/beartype/blob/432cdcf4458fc573669dc425585f0d6aad70afa0/beartype_test/a90_func/a40_claw/external/test_claw_crosshair.py#L28 |
| License | MIT (`LICENSE#L1`) |
| Activity | 3534 stars, last commit 2027-01-02 |
| Contact channel | https://github.com/beartype/beartype/issues |
| accessed_at | 2027-01-02 |

Why it is only a backup: CrossHair is used in an optional integration test for
import-hook compatibility, not to check user contracts; the target module is
intentionally buggy for the test. Its docs list other runtime contract tools as
related work, which could confuse the pilot story. The project is large and
maintainer bandwidth is limited.

### B2. hypothesis-crosshair (pschanely)

| Field | Value |
| --- | --- |
| Repository | https://github.com/pschanely/hypothesis-crosshair |
| Pinned commit | `649065acf0ded3b9f782397d61a273a88867f6cc` (2026-12-29) |
| Evidence style | Hypothesis provider plugin that runs tests through CrossHair; README example uses assert |
| Dependency declaration | https://github.com/pschanely/hypothesis-crosshair/blob/649065acf0ded3b9f782397d61a273a88867f6cc/pyproject.toml#L17 (`crosshair-tool>=0.0.119`) |
| Backend example | https://github.com/pschanely/hypothesis-crosshair/blob/649065acf0ded3b9f782397d61a273a88867f6cc/README.md#L21 |
| Assert example | https://github.com/pschanely/hypothesis-crosshair/blob/649065acf0ded3b9f782397d61a273a88867f6cc/README.md#L24 |
| License | MIT (`LICENSE#L1`) |
| Activity | 30 stars, last commit 2026-12-29 |
| Contact channel | https://github.com/pschanely/hypothesis-crosshair/issues |
| accessed_at | 2027-01-02 |

Why it is only a backup: it is a clean, focused CrossHair integration, but its
maintainer is also the CrossHair maintainer. It is not independent adoption
evidence; use it as a technical review partner for adapter protocol and honest
status semantics, not as a pilot count.

### B3. codeflash (codeflash-ai)

| Field | Value |
| --- | --- |
| Repository | https://github.com/codeflash-ai/codeflash |
| Pinned commit | `a3a38efc9ec3d0a52a23056fd0a069863398a7ce` (2026-05-30; GitHub push date on other refs is 2026-11-26) |
| Evidence style | Production CrossHair Cover invocation for concolic coverage tests on typed functions |
| Dependency declaration | https://github.com/codeflash-ai/codeflash/blob/a3a38efc9ec3d0a52a23056fd0a069863398a7ce/pyproject.toml#L48 |
| Availability check | https://github.com/codeflash-ai/codeflash/blob/a3a38efc9ec3d0a52a23056fd0a069863398a7ce/codeflash/languages/python/support.py#L1275 |
| CrossHair command | https://github.com/codeflash-ai/codeflash/blob/a3a38efc9ec3d0a52a23056fd0a069863398a7ce/codeflash/languages/python/support.py#L1302 |
| License | Business Source License 1.1 (`LICENSE#L1`), source-available, not OSI-approved |
| Activity | 254 stars, last commit on default branch 2026-05-30 |
| Contact channel | https://github.com/codeflash-ai/codeflash/issues |
| accessed_at | 2027-01-02 |

Why it is only a backup: the license restricts production and commercial use,
so it must not appear in an "open-source user" list or marketing case study
without written permission. Its default branch commit is older than the other
candidates, and it runs CrossHair Cover for coverage rather than contract
checking; a pilot would be indirect.

## Cross-cutting findings

F1. No external pyprove v2 user exists yet. GitHub code search for `@pyprove`
on 2027-01-02 found 69 files, all in `flouffy0/pyprove`. Every row is a
prospective pilot that would add pyprove v2 clauses to one pure helper and run
the falsification mode; none is evidence of existing usage.

F2. CrossHair and assertion-based checking have real maintained users.
bernstein, hypothesis, llm-rosetta, tsbootstrap, nab, beartype and
hypothesis-crosshair all have checked-in CrossHair invocations, pins or test
targets; codeflash invokes CrossHair Cover in product code. They already
understand symbolic execution, so the pilot conversation is about honest
statuses and CI integration, not about explaining why falsification matters.

F3. Assertions are not pyprove v2 clauses. `assert` statements can be explored
with `assert-baseline` (`crosshair check --analysis_kind asserts`), but pyprove
only extracts `@pyprove` v2 `requires`/`ensures` clauses and its CrossHair
adapter generates a harness from those clauses. A pyprove pilot must
`v2-annotate` one module; there is no automatic conversion from asserts or from
another contract library (ADR-0034).

F4. License mix across the five primary rows is MIT (3), Apache-2.0 (1) and
MPL-2.0 (1); backups add MIT (2) and a BSL 1.1 source-available project (1).
Public write-ups need per-project permission; never copy candidate code into
pyprove tests; do not label the BSL project open source.

F5. Discovery used GitHub code search for CrossHair dependency pins and
workflows, then inspected each checkout. Repositories that imported or pinned a
different external contract library, or that merely mentioned a tool without a
checked-in target, were excluded. The eight rows above contain only assertion
or CrossHair/CrossHair-adjacent evidence.

F6. Contact only through public issue trackers, one message per project, no
email harvesting, and no follow-up after a refusal. The message below is a
draft; item-2403 sends it only after the owner approves outreach and the
readiness gates pass.

## Excluded during research

- `flouffy0/pyprove`: the upstream project, not an external user.
- `pschanely/CrossHair`: the tool vendor, not an independent pilot candidate.
- Repositories whose current tree imports or pins another external runtime
  contract library: excluded without contacting, per ADR-0034.
- Repositories that only list `crosshair-tool` in dev tooling without a
  checked-in test, command or workflow: not counted as concrete candidates.
- Port-patch mirrors and unrelated forks: ignored rather than treated as
  separate projects.

## Risks

| Risk | Effect | Mitigation |
| --- | --- | --- |
| Licensing | MPL-2.0, Apache-2.0, MIT with brand terms and BSL create different publication limits | Ask for written permission before any case study; never copy code into tests; do not call the BSL project open source |
| Willingness | Maintainers may be busy or see pyprove as adjacent to CrossHair or Hypothesis | Ask for one pure helper and one command; accept a one-line refusal |
| Maintenance | nab is small and young; tsbootstrap has a narrow symbolic surface; codeflash has an older default commit | Keep backups; recheck commits before outreach; do not depend on one project for the pilot count |
| Soundness | NumPy, network, gateway and service code cannot be proved | Claim only falsify for these modules; keep `unsupported` visible |
| Misrepresentation | A clean CrossHair run can look like proof | Every message and report states that `no_counterexample` is not `proved`; `assert-baseline` is not a pyprove verdict |
| Technical fit | Candidates have no `@pyprove` v2 decorators | Pilot is `v2-annotate` for one module; timebox it and fail closed on unsupported clauses |

## Outreach message template (not sent in this item)

```text
Subject: one-command contract check for <project>

Hello,

I maintain pyprove (https://github.com/flouffy0/pyprove), an open-source
checker that reads pyprove v2 @pyprove contracts from Python source and
reports proved, failed with a counterexample, or no_counterexample.

<project> uses CrossHair and/or assertion-based checks in <module or path>.
Would you be willing to run a one-module pilot? We would add a few pyprove v2
requires/ensures clauses to <pure helper> and run the falsification profile
(pyprove setup --profile falsify; pyprove verify --require no-counterexample)
once that release is available, or compare against your existing CrossHair or
assert run. A clean falsification run is labelled no_counterexample, never
proved. There is no telemetry, nothing is published without your permission,
and a one-line "not interested" is a fine answer.

Commands and expected output are in the quickstart:
<quickstart URL from item 2340>

Thanks,
<name>
```

Rules for item-2403: one contact per project, public tracker only, start with
the five primary candidates, use backups only after a primary declines or is
unreachable, no follow-up after refusal, and no publication of names or outputs
without permission.

## Readiness gates before outreach

| Gate | Item | State on this branch |
| --- | --- | --- |
| pyprove v2 is the only extraction frontend; external frontend code removed | 2407, 2408 | ADR-0034 accepted; removal and ADR update in progress |
| `no_counterexample` status, CrossHair mapping and explicit gate mode | 2330, 2331, 2333, 2335 | status token and docs exist; mapping and gate mode planned |
| Isolated setup for touchstone, crosshair and nagini | 2321, 2323, 2324 | `setup` shell validates touchstone only; installs planned |
| Setup profiles proved/falsify/loops/all | 2325 | planned |
| Real pyprove v2 quickstart kernel and falsification example | 2340, 2335 | planned |
| Quickstart and tutorial docs with setup profiles | 2341, 2342 | planned |
| Public reproducible benchmark | 2400 | planned |
| Case-study and feedback templates | 2402 | done (PR #80) |
| Owner approval for outreach | 2403 | required before sending |

## Verification log

- Date: 2027-01-02. Web access available; no claims are offline or unverified.
- Repository metadata: GitHub REST `repos/<owner>/<repo>` endpoint via
  `curl` for stars, license, last push, default branch on 2027-01-02. GitHub may
  report `NOASSERTION` for custom license files; the pinned `LICENSE` file was
  read separately.
- Checkouts: `git clone --depth 1` per candidate, then `git rev-parse HEAD`
  for the pinned SHA and `git log -1 --format=%cI` for the commit date.
- Evidence: `grep -n` in each pinned checkout for CrossHair imports, settings,
  workflow commands, dependency declarations and `assert` lines.
- Candidate discovery: GitHub code search (`gh api -X GET search/code`) for
  `crosshair-tool filename:pyproject.toml`, `crosshair filename:requirements`
  and repository-qualified searches, followed by local inspection.
- pyprove v2 usage search: `gh api -X GET search/code -f 'q="@pyprove"
  language:Python'` returned 69 files, all under `flouffy0/pyprove`, on
  2027-01-02.
- Every link in this file was constructed from a pinned commit and fetched or
  resolved on 2027-01-02.
