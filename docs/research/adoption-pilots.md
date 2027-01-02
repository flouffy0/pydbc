# Adoption pilots: contract-carrying Python projects (2027-01-02)

Research for item-2401. No project or maintainer was contacted while this file
was written. Every candidate was checked on 2027-01-02 by shallow-cloning the
repository, pinning the checkout to one commit, and searching that checkout;
GitHub REST metadata supplied stars, license and last-push dates. Each claim
below carries a permalink at the pinned commit and an `accessed_at` date.

## Why these projects

pyprove can only be adopted where Python code already states contracts.
ADR-0026 and items 2310-2315 ingest `icontract` and `deal` decorators into
manifest v2 without a rewrite, so projects using those frontends are the
realistic first pilots. The second tier (ADR-0030 and ADR-0031, items 2331 and
2335) is an explicit `no_counterexample` falsification mode for code outside the
proved fragment.

Fit vocabulary used below:

- `proved`: unbounded evidence from Touchstone or Nagini with a complete
  guarantee scope. Only pure, closed, typed kernels qualify.
- `falsify`: CrossHair-backed mode. A clean run yields `no_counterexample`,
  never `proved`; a witness yields `failed`.
- `rewrite`: convert decorators to `@pyprove` v2. ADR-0026 exists to avoid
  this, so it is a last resort, not a pilot plan.

Readiness at this branch (version 0.2.1, commit `e366bab`):
`src/pyprove/extract.py` has no icontract or deal handling yet, so the
frontends and the falsification gate are planned rather than shipped. Outreach
in item-2403 must wait for the gates in "Readiness gates" below.

## Summary

| # | Project | Frontend | License | Last commit | Stars | Realistic mode |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | mit-ll-responsible-ai/equine | icontract | MIT | 2027-01-01 | 21 | falsify |
| 2 | leshchenko1979/fast_bitrix24 | icontract | MIT | 2026-08-24 | 203 | falsify, some proved |
| 3 | SwissDataScienceCenter/renku-python | deal | Apache-2.0 | 2024-07-11 | 37 | falsify |
| 4 | Reveal-Energy-Services/orchid-python-api | deal | Apache-2.0 | 2026-10-14 | 0 | falsify |
| 5 | LesFruitsDefendus/saskatoon-ng | deal | AGPL-3.0 | 2026-12-17 | 12 | falsify |
| B1 | 9600dev/mmr | deal + CrossHair | Apache-2.0 + Commons Clause | 2026-12-31 | 134 | falsify (already runs CrossHair) |
| B2 | HypothesisWorks/hypothesis | CrossHair, asserts | MPL-2.0 | 2026-12-31 | 9504 | falsify |

All rows were accessed on 2027-01-02.

## 1. equine (MIT Lincoln Laboratory)

| Field | Value |
| --- | --- |
| Repository | https://github.com/mit-ll-responsible-ai/equine |
| Pinned commit | `fb2fa65cdbce66555eae15a02496cf14a61978a8` (2027-01-01) |
| Contract style | `icontract` require/ensure lambdas on typed helpers, combined with `@beartype` |
| Require evidence | https://github.com/mit-ll-responsible-ai/equine/blob/fb2fa65cdbce66555eae15a02496cf14a61978a8/src/equine/utils.py#L2214 |
| Ensure evidence | https://github.com/mit-ll-responsible-ai/equine/blob/fb2fa65cdbce66555eae15a02496cf14a61978a8/src/equine/utils.py#L2039 |
| Dependency declaration | https://github.com/mit-ll-responsible-ai/equine/blob/fb2fa65cdbce66555eae15a02496cf14a61978a8/pyproject.toml#L30 (`icontract >= 2.6.2`) |
| Contract tests | `pyproject.toml#L171` documents tests marked `contracts`; `tests/test_properties.py#L24` imports icontract |
| License | MIT (`LICENSE` begins "MIT License") |
| Activity | 21 stars, last commit 2027-01-01 |
| Contact channel | https://github.com/mit-ll-responsible-ai/equine/issues |
| accessed_at | 2027-01-02 |

Contract usage: 6 `@icontract.require` and 8 `@icontract.ensure` decorators
under `src/equine`, for example
`@icontract.require(lambda train_y, selected_labels: len(selected_labels) <= len(train_y))`
and `@icontract.ensure(lambda result: result >= 0.0)`.

Why pyprove helps:

- The conditions are plain lambdas over parameters and `result`, exactly the
  shape items 2310-2311 extract, so no rewrite is needed.
- falsify: most of the library consumes `torch.Tensor` and `numpy` arrays,
  which are outside the current proved fragment. CrossHair can still attempt
  the metric helpers and report `failed` with a witness or
  `no_counterexample`.
- proved: unlikely for the tensor code because tensors are not modelled;
  only a few scalar helpers could qualify after the proved fragment grows.
  Do not promise proved for this project.

Risks: torch and numpy make most obligations `unsupported`; MIT license is
compatible with a public case study.

## 2. fast_bitrix24

| Field | Value |
| --- | --- |
| Repository | https://github.com/leshchenko1979/fast_bitrix24 |
| Pinned commit | `9a50cf1f41eaade6ec1e12c4b098fb2081c13248` (2026-08-24) |
| Contract style | `icontract` decorators with lambda and `self` conditions, plus `@beartype` |
| Require evidence | https://github.com/leshchenko1979/fast_bitrix24/blob/9a50cf1f41eaade6ec1e12c4b098fb2081c13248/fast_bitrix24/user_request.py#L39 |
| Ensure evidence | https://github.com/leshchenko1979/fast_bitrix24/blob/9a50cf1f41eaade6ec1e12c4b098fb2081c13248/fast_bitrix24/user_request.py#L62 |
| Dependency declaration | https://github.com/leshchenko1979/fast_bitrix24/blob/9a50cf1f41eaade6ec1e12c4b098fb2081c13248/setup.py#L17 |
| License | MIT |
| Activity | 203 stars, last commit 2026-08-24 |
| Contact channel | https://github.com/leshchenko1979/fast_bitrix24/issues |
| accessed_at | 2027-01-02 |

Contract usage: 11 `@icontract.require` and 1 `@icontract.ensure` under
`fast_bitrix24`, for example `@icontract.require(lambda method: method, "Method cannot be empty")`
and `@icontract.require(lambda self: isinstance(self.results, list))`.

Why pyprove helps:

- falsify: the request builders have list and string preconditions that
  CrossHair can exercise with concrete payloads, producing a witness or
  `no_counterexample`.
- proved: a few constructors and pure parameter builders may qualify once the
  icontract frontend lands and measured evidence exists; do not advertise this
  before a corpus case proves it. The asynchronous HTTP path never will and
  must stay `uncontracted` or `unsupported`.
- The `self`-based conditions read attributes, so the frontend must fail closed
  on them (items 2312 and 2315) instead of guessing.

Risks: one active maintainer; async and network code dominate the package, so
the provable surface is small.

## 3. renku-python (Swiss Data Science Center)

| Field | Value |
| --- | --- |
| Repository | https://github.com/SwissDataScienceCenter/renku-python |
| Pinned commit | `b2418a15c89e16e4442a1ecf11f703f4e15922e8` (2024-07-11) |
| Contract style | `deal` pre/post/ensure lambdas with a `_` first parameter |
| Require evidence | https://github.com/SwissDataScienceCenter/renku-python/blob/b2418a15c89e16e4442a1ecf11f703f4e15922e8/renku/infrastructure/gateway/plan_gateway.py#L66 |
| Ensure evidence | https://github.com/SwissDataScienceCenter/renku-python/blob/b2418a15c89e16e4442a1ecf11f703f4e15922e8/renku/domain_model/provenance/activity.py#L100 |
| Post evidence | https://github.com/SwissDataScienceCenter/renku-python/blob/b2418a15c89e16e4442a1ecf11f703f4e15922e8/renku/domain_model/provenance/activity.py#L139 |
| Dependency declaration | https://github.com/SwissDataScienceCenter/renku-python/blob/b2418a15c89e16e4442a1ecf11f703f4e15922e8/pyproject.toml#L63 (`deal = "~4.24.3"`) |
| License | Apache-2.0 |
| Activity | 37 stars, last commit 2024-07-11 |
| Contact channel | https://github.com/SwissDataScienceCenter/renku-python/issues |
| accessed_at | 2027-01-02 |

Contract usage: 12 `@deal.pre`, 11 `@deal.ensure` and 1 `@deal.post` under
`renku`, for example
`@deal.ensure(lambda self, *_, result, **kwargs: self.ended_at_time >= self.started_at_time)`.

Why pyprove helps:

- falsify: the timestamp-ordering invariants are good falsification targets;
  CrossHair can attempt constructor sequences that end an activity before it
  starts, and must report `unknown` where `datetime` is not modelled.
- proved: not realistic, because datetime, SQLAlchemy and network contexts are
  open. Report `unsupported` rather than overclaim.
- The project uses deal lambda conditions, not the deal string form; item 2313
  only parses strings. See finding F1.

Risks: last commit on the default branch is 2024-07-11, so maintainer
responsiveness is uncertain; Apache-2.0 is compatible with a case study.

## 4. orchid-python-api (Reveal Energy Services)

| Field | Value |
| --- | --- |
| Repository | https://github.com/Reveal-Energy-Services/orchid-python-api |
| Pinned commit | `1a03ed4cdefbbdab32e086e07f74606fd809c9a5` (2026-10-14) |
| Contract style | `deal` preconditions with named validators and lambdas |
| Evidence | https://github.com/Reveal-Energy-Services/orchid-python-api/blob/1a03ed4cdefbbdab32e086e07f74606fd809c9a5/orchid/project_store.py#L94 |
| Dependency declaration | https://github.com/Reveal-Energy-Services/orchid-python-api/blob/1a03ed4cdefbbdab32e086e07f74606fd809c9a5/pyproject.toml#L66 (`deal = "^4.24.4"`) |
| License | Apache-2.0 |
| Activity | 0 stars, last commit 2026-10-14 |
| Contact channel | https://github.com/Reveal-Energy-Services/orchid-python-api/issues |
| accessed_at | 2027-01-02 |

Contract usage: 24 `@deal.pre` decorators under `orchid`, for example
`@deal.pre(validation.arg_not_none)` and
`@deal.pre(validation.arg_neither_empty_nor_all_whitespace)`.

Why pyprove helps:

- falsify: argument validation on path strings (None, empty, whitespace) is a
  good falsification case and a good demonstration of `failed` witnesses.
- proved: possible only for pure validators; the store talks to a .NET product
  through COM, so most of the module stays `unsupported`.
- Named predicate validators are function calls, not lambda expressions; the
  deal frontend must reject them or resolve them explicitly, never guess.

Risks: 0 stars suggests a small or internal audience; the package wraps the
commercial Orchid product (KAPPA mark), so a public case study needs company
approval.

## 5. saskatoon-ng (Les Fruits Defendus)

| Field | Value |
| --- | --- |
| Repository | https://github.com/LesFruitsDefendus/saskatoon-ng |
| Pinned commit | `d15fd99472060c7e065061bf3ccc83c937cc6445` (2026-12-17) |
| Contract style | `deal` preconditions with lambdas and one named predicate |
| Evidence | https://github.com/LesFruitsDefendus/saskatoon-ng/blob/d15fd99472060c7e065061bf3ccc83c937cc6445/saskatoon/member/utils.py#L44 |
| Dependency declaration | https://github.com/LesFruitsDefendus/saskatoon-ng/blob/d15fd99472060c7e065061bf3ccc83c937cc6445/setup.py#L51 (`deal>=4,<5`) |
| License | AGPL-3.0 |
| Activity | 12 stars, last commit 2026-12-17 |
| Contact channel | https://github.com/LesFruitsDefendus/saskatoon-ng/issues |
| accessed_at | 2027-01-02 |

Contract usage: 3 `@deal.pre` decorators in `saskatoon/member/utils.py`,
for example `@deal.pre(lambda _: _.start < _.end, message="end must be later then start")`
and an offset-aware check `lambda _: _.start.tzinfo is not None and _.end.tzinfo is not None`.

Why pyprove helps:

- falsify: date and timezone preconditions are exactly where counterexamples
  are valuable; CrossHair can attempt to find a naive datetime or a buffer
  that crosses a daylight-saving boundary, and may stay `unknown` where
  `datetime` is opaque.
- proved: not realistic because datetime and Django are open contexts.
- The contracts sit on a pure helper, so a single-module trial is cheap for the
  maintainers.

Risks: AGPL-3.0 means a public case study is fine but code must not be copied
into pyprove; the project is small and volunteer-run.

## Backup candidates

### B1. mmr (9600dev)

| Field | Value |
| --- | --- |
| Repository | https://github.com/9600dev/mmr |
| Pinned commit | `30be1e1a5a49501ea1bb6b554948cd9e86a8da8f` (2026-12-31) |
| Contract style | `deal` pre/ensure lambdas (60 pre, 459 ensure under `trader`) |
| Evidence | https://github.com/9600dev/mmr/blob/30be1e1a5a49501ea1bb6b554948cd9e86a8da8f/trader/triggers/risk_budget.py#L30 |
| CrossHair usage | `pyproject.toml#L93` pins `crosshair-tool>=0.0.109` as a "symbolic-execution checker for deal contracts (dev-only)"; `scripts/crosshair_check.py` drives it |
| License | Apache-2.0 with Commons Clause (`LICENSE.md#L1`), source-available, not OSI-approved |
| Activity | 134 stars, last commit 2026-12-31 |
| Contact channel | https://github.com/9600dev/mmr/issues |
| accessed_at | 2027-01-02 |

Why it is only a backup: it is the closest technical match, because the project
already runs CrossHair against deal contracts and would understand a
`no_counterexample` verdict immediately. The license forbids selling the
software, so it is not open source and must not appear in an "OSS user" list or
a marketing case study without written permission.

### B2. hypothesis (HypothesisWorks)

| Field | Value |
| --- | --- |
| Repository | https://github.com/HypothesisWorks/hypothesis |
| Pinned commit | `05b86a76d215d78de7d26491847f5f7f2a841fa2` (2026-12-31) |
| Contract style | property-based tests with asserts, executed under CrossHair |
| Evidence | https://github.com/HypothesisWorks/hypothesis/blob/05b86a76d215d78de7d26491847f5f7f2a841fa2/hypothesis/pyproject.toml#L118 (the `crosshair` extra) |
| CI evidence | https://github.com/HypothesisWorks/hypothesis/blob/05b86a76d215d78de7d26491847f5f7f2a841fa2/.github/workflows/main.yml#L151 (groups named `check-crosshair-custom-*`) |
| License | MPL-2.0 |
| Activity | 9504 stars, last commit 2026-12-31 |
| Contact channel | https://github.com/HypothesisWorks/hypothesis/issues |
| accessed_at | 2027-01-02 |

Why it is only a backup: the project has no icontract or deal contracts, so a
pilot would test only the falsification tier. It is valuable as a credibility
signal because it already treats CrossHair as a supported tool, but maintainer
bandwidth is scarce and the project is not a contract-frontend user.

## Cross-cutting findings

F1. deal lambda conditions are the norm; the planned frontend parses strings.
The three primary deal projects and backup B1 all use lambda conditions
(0 of 4 use the string form). Item 2313 targets `@deal.pre("x > 0")` strings,
so renku, orchid, saskatoon and mmr cannot be piloted without either a
deal-lambda extension or a rewrite. Proposal: add a small follow-up item that maps
`@deal.pre(lambda ...)` with argument-name parameters to v2 requirements, and
fail closed on free names. Record this as a blocker for the three deal pilots.

F2. The icontract lambda shape already matches items 2310-2311. equine and
fast_bitrix24 need no rewrite; only attribute-reading conditions
(`self.results`) must be rejected by items 2312 and 2315.

F3. Symbolic falsification has prior art. mmr and hypothesis already run
CrossHair, and serenecode markets contract checking, so pyprove's
differentiator is the honest status model: a clean run is
`no_counterexample`, never `proved`, and a witness is `failed` with exit code
semantics documented in `docs/statuses.md`.

F4. License mix across the five primary candidates: MIT (2), Apache-2.0 (2),
AGPL-3.0 (1). Backups add source-available (Commons Clause) and MPL-2.0. Public
write-ups need per-project permission; AGPL code must not be copied into
pyprove tests.

F5. Real-world icontract adoption is thin. GitHub code search found a small set
of maintained users (equine, fast_bitrix24, serenecode, aas-core dev tooling,
Parquery projects). serenecode is a competing verification framework and
Parquery projects share icontract's maintainer, so both are review contacts
rather than pilots.

F6. Contact only through public issue trackers, one message per project, no
email harvesting and no follow-up after a refusal. The message below is a draft;
item-2403 sends it only after the owner approves outreach.

## Excluded during research

- `baidu-research/tripmaster`: a code-search hit for an icontract import, but
  the current `main` at `50806b54eeb6` has no icontract usage. Dropped rather
  than reported.
- `helgster77/serenecode`: 978 `@icontract.require` decorators under `src`,
  but it is a competing verification framework, so it is a review contact.
- `normalform-ai/clauz3`: deal-heavy, but it vendors a solver and has a
  `NOASSERTION` license; not a clean pilot.
- `Parquery/*` projects: same maintainer as icontract; useful for semantic
  review, not as independent adoption evidence.

## Risks

| Risk | Effect | Mitigation |
| --- | --- | --- |
| Licensing | AGPL (saskatoon) and Commons Clause (mmr) limit publication and code reuse | Ask for written permission before any case study; never copy code into tests |
| Willingness | Maintainers may be busy or see pyprove as adjacent to their tooling | Ask for one module and one command; accept a one-line refusal |
| Maintenance | renku last committed 2024-07; orchid has 0 stars | Keep two backups; do not depend on one project for the pilot count |
| Soundness | torch, numpy, datetime and network code cannot be proved | Only claim falsify for those modules; keep `unsupported` visible |
| Misrepresentation | A clean CrossHair run can look like proof | Every message and report states that `no_counterexample` is not `proved` |

## Outreach message template (not sent in this item)

```text
Subject: one-command contract check for <project>

Hello,

I maintain pyprove (https://github.com/flouffy0/pyprove), an open-source
checker that reads icontract and deal contracts from Python source and
reports proved, failed with a counterexample, or no_counterexample.

<project> uses <icontract|deal> in <module or path>. Would you be willing to
run one command on one module and reply with the output? A clean
falsification run is labelled no_counterexample, never proved. There is no
telemetry, nothing is published without your permission, and a one-line
"not interested" is a fine answer.

Commands and the expected output are in the quickstart:
<quickstart URL from item 2340>

Thanks,
<name>
```

Rules for item-2403: one contact per project, public tracker only, no
follow-up after a refusal, and no publication of names or outputs without
permission.

## Readiness gates before outreach

| Gate | Item |
| --- | --- |
| icontract require/ensure extraction | 2310, 2311 |
| icontract fail-closed diagnostics | 2312 |
| deal string extraction | 2313, 2314, 2315 |
| deal lambda extraction (gap found here) | no item yet, proposed follow-up |
| falsification gate and honest statuses | 2331, 2335 |
| isolated CrossHair setup and profiles | 2323, 2325 |
| quickstart with a real icontract project | 2340 |
| public reproducible benchmark | 2400 |
| case-study and feedback templates | 2402 |

## Verification log

- Date: 2027-01-02. Web access available; no claims are offline or unverified.
- Repository metadata: `gh api repos/<owner>/<repo>` for stars, license,
  last push and default branch.
- Contract evidence: GitHub code search (`gh api -X GET search/code`) to find
  candidates, then `git clone --depth 1` and `grep -rIn --include='*.py'` in the
  checkout. Counts quoted above come from those checkouts at the pinned SHAs.
- Pinned SHAs were taken with `git rev-parse HEAD` in each checkout, except
  hypothesis, where the commit API returned `05b86a76d215`.
- Every URL in this file was fetched or resolved on 2027-01-02.
