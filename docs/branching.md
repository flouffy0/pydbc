# Branching, review and releases

The public GitHub repository is `flouffy0/pydbc`. It has two protected
branches:

- `dev`: integration and default branch. Anyone can open a pull request
  from a fork or a feature branch.
- `main`: release-only branch. Pull requests into `main` must come from
  `dev` in `flouffy0/pydbc`; forks and other head branches are rejected by
  the required `source-branch` check.

## Rules enforced on both branches

Rulesets are versioned in `.github/rulesets/dev.json` and
`.github/rulesets/main.json` and applied with:

```sh
scripts/apply-github-rulesets.sh
```

Both rulesets enforce:

- pull requests required; no direct pushes;
- rebase-only merges and linear history; squash and merge commits are disabled;
- deletion and force pushes blocked;
- required status checks evaluated against the latest base branch;
- required review threads resolved.

The `main` ruleset has an empty bypass list. The `dev` ruleset grants
bypass only to the write deploy key `pydbc-dev-sync`, whose private key is
stored as the `PYDBC_DEV_SYNC_KEY` Actions secret, so the release workflow
can reset `dev` to the rebased `main` release commit after a successful or
failed release attempt; no human has bypass access.

Required checks:

- `dev`: `hermetic gate (Python 3.12)` and
  `hermetic gate (Python 3.13)`.
- `main`: the two hermetic checks plus `source-branch`,
  `release-metadata` and `real-backends`.

`real-backends` runs only on pull requests targeting `main`, manual
dispatch and the weekly schedule; it is intentionally not required on
ordinary `dev` pull requests.

## Maintainers and temporary single-owner approval

Only the owner `@flouffy0` and future maintainers have repository write
access. Ordinary contributors work from forks and open pull requests to
`dev`. `.github/CODEOWNERS` currently contains:

```
* @flouffy0
```

GitHub forbids authors from approving their own pull requests. Because
`@flouffy0` is currently the only owner/maintainer, both rulesets temporarily
use `required_approving_review_count: 0` and
`require_code_owner_review: false`. Pull requests, required checks, linear
history and rebase-only merge remain mandatory.

When a second maintainer with write access is added:

1. Add the maintainer to `.github/CODEOWNERS` alongside `@flouffy0`.
2. Set `required_approving_review_count: 1`,
   `require_code_owner_review: true` and
   `require_last_push_approval: true` in both ruleset JSON files.
3. Re-run `scripts/apply-github-rulesets.sh` and verify the readback.

Until then, the owner exception is explicit; no bypass actors are configured.

## Pull request and release flow

1. Feature or fix pull request targets `dev`; required hermetic checks must
   pass and the branch must be rebased on `dev` (no merge commits).
2. Release preparation is a pull request to `dev` that updates the version
   in `pyproject.toml` and adds the matching heading to `CHANGELOG.md`.
3. Open a dedicated `dev -> main` release pull request. `source-branch`,
   `release-metadata`, hermetic checks and `real-backends` must pass.
4. Merge the release pull request with **Rebase and merge**. No squash or
   merge commit is used.
5. The push to `main` runs `.github/workflows/release.yml`, which builds
   the wheel and sdist, creates annotated tag `v<version>`, creates the
   GitHub Release with both artifacts, publishes `pydbc-contracts` to PyPI
   with Trusted Publishing, and then resets `dev` to the `main` release
   commit so both branches keep linear, aligned histories.
6. GitHub's rebase-and-merge rewrites commit SHAs; the final reset step in
   `release.yml` is what restores `dev` to the rebased `main` history. If
   the sync step fails, resynchronize `dev` with `main` before the next
   release pull request.

The PyPI distribution name is `pydbc-contracts` because `pydbc` is occupied
by an unrelated legacy project; the Python import package remains `pydbc`.
Before the first release, the owner must create a pending Trusted Publisher
on PyPI for owner `flouffy0`, repository `pydbc`, workflow `release.yml`
and environment `pypi`.

## Bootstrap and recovery

The public repository was bootstrapped with an initial `main` push, then
`dev` as the default branch and rulesets applied before the first release
pull request. `release.yml` is idempotent for retries: an existing tag at
the same commit, an existing PyPI version and an existing GitHub Release are
accepted or skipped, while a tag at another commit fails.

Never force-push `dev` or `main`. If a ruleset must be changed, edit the
versioned JSON, open a pull request through the normal flow, then run the
apply script and confirm the readback.
