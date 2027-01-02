# Repository ADRs

Architecture Decision Records for pyprove live in this directory. Each record
has a stable four-digit number, a front matter block and a fixed section set.

## Front matter

Every ADR starts with YAML front matter containing:

- `id`: `pyprove/NNNN`, matching the file number.
- `title`: one-line decision summary.
- `status`: one of `accepted`, `superseded` or `rejected`.
- `date`: decision date in `YYYY-MM-DD`.
- `decided_by`: who accepted the decision, such as `owner (YYYY-MM-DD)`.

## Sections

Every ADR contains the sections `Problem`, `Criteria`, `Options`,
`Decision`, `Rules`, `Check`, `Consequences` and `Revisit when`.

## Status rules

- An ADR starts as `accepted` with the owner and decision date recorded in
  `decided_by`, or as `rejected` when the owner declines it.
- Only an accepted ADR is binding. A rejected ADR is never marked accepted.
- An accepted ADR is never edited to change its decision. A later ADR that
  replaces it gets a new number and sets the older record's status to
  `superseded`, linking the replacement.
- File names are `NNNN-short-slug.md` and never reused.

## Index

| ID | Title | Status | File |
| --- | --- | --- | --- |
| 0010 | Evidence-gated per-adapter proved scope expansion | accepted | [0010-evidence-gated-proved-scope-expansion.md](0010-evidence-gated-proved-scope-expansion.md) |
| 0011 | CLI-only verification and removal of the optional MCP wrapper | accepted | [0011-cli-only-verification.md](0011-cli-only-verification.md) |
| 0012 | Semantics-preserving Nagini lowering for min/max arity and negative literal divisors | accepted | [0012-nagini-lowering.md](0012-nagini-lowering.md) |
| 0015 | Guarded positive variable integer divisors in the Nagini proved subset | accepted | [0015-guarded-variable-divisors.md](0015-guarded-variable-divisors.md) |
| 0016 | Full rename to pyprove with deletion of old release artifacts | accepted | [0016-full-rename-to-pyprove.md](0016-full-rename-to-pyprove.md) |
| 0018 | @pyprove opt-in decorator plus lazy Nagini-style literal specification calls | accepted | [0018-opt-in-decorator-lazy-specifications.md](0018-opt-in-decorator-lazy-specifications.md) |
| 0019 | Optional typed literals, typed binders and typed result/struct grammar | accepted | [0019-typed-literals-binders.md](0019-typed-literals-binders.md) |
| 0026 | Ingest icontract and deal contracts into manifest v2 instead of requiring a pyprove-specific dialect | superseded by 0034 | [0026-ingest-icontract-deal-contracts.md](0026-ingest-icontract-deal-contracts.md) |
| 0027 | Target pure typed Python kernels in CI and make measured real-backend capability the limit of advertised features | accepted | [0027-target-honest-ci-contracts.md](0027-target-honest-ci-contracts.md) |
| 0028 | Expand real proved coverage evidence-first on Touchstone and Nagini, starting with a realistic typed-kernel corpus | accepted | [0028-grow-proved-scope-evidence-first.md](0028-grow-proved-scope-evidence-first.md) |
| 0029 | Keep the base wheel dependency-free while adding an explicit one-command setup that installs a pinned real backend in isolation | accepted | [0029-keep-core-zero-dependency.md](0029-keep-core-zero-dependency.md) |
| 0030 | Add an explicit no-counterexample falsification gate mode with its own honest status, keeping proved as the strict default | accepted | [0030-add-falsification-gate-mode.md](0030-add-falsification-gate-mode.md) |
| 0031 | Scope pyprove as two tiers: strict proved kernels plus broad honest falsification/contract testing, with proof expansion evidence-first | accepted | [0031-two-tier-product-scope.md](0031-two-tier-product-scope.md) |
| 0032 | Define and compatibility-test a stable public contract for 1.0 covering manifest/canonical v2, adapter protocol 1, CLI exit codes and Python 3.12-3.14 | accepted | [0032-public-stability-contract-for-1-0.md](0032-public-stability-contract-for-1-0.md) |
| 0033 | Adopt external pilot validation, regular releases and shared maintenance as explicit roadmap work before any 1.0 claim | accepted | [0033-external-validation-release-cadence.md](0033-external-validation-release-cadence.md) |
| 0034 | Use pyprove v2 as the only contract frontend; drop icontract and deal integration | accepted | [0034-use-pyprove-v2-as-the-only-contract-frontend.md](0034-use-pyprove-v2-as-the-only-contract-frontend.md) |

## Historical records

ADR-0010, 0011, 0012, 0015, 0016, 0018 and 0019 predate repository ADR
files and were migrated in item-2302 from the planning files that recorded
them. Their source plans record Context, Decision, Consequences and affected
paths rather than the full standard section set; missing sections are marked
not recorded rather than reconstructed. References in prose to those numbers
resolve to these files.
