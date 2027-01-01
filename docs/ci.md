# Continuous integration

This repository defines GitHub Actions workflows under `.github/workflows/`.
The branch model is described in `docs/branching.md`: pull requests target
`dev` for integration, and dedicated `dev -> main` pull requests are
releases. Rulesets live in `.github/rulesets/` and are applied with
`scripts/apply-github-rulesets.sh`.

## Hermetic CI (`.github/workflows/ci.yml`)

Runs on pull requests and pushes for `dev` and `main`, plus manual dispatch,
for Python 3.12 and 3.13. It pins uv 0.11.17 and runs:

```sh
scripts/check-gates.sh
```

The workflow has no step that downloads ESBMC, Nagini, Java or any external
proof binary. The gate itself runs `uv sync --locked`, verifies exact pinned
ruff 0.17.6 and ty 0.0.110, runs `ruff format --check`, `ruff check --no-fix`,
`ty check --error-on-warning`, pytest, the benchmark contract test,
`scripts/run_verification.py`, `uv build` and
`scripts/check_production_install.py`. The production-install check builds
the wheel and verifies an isolated offline venv contains only the
`pyprove` distribution, no backend or solver distribution, and all
five lazy adapter entry points.

Required checks on pull requests to `dev` are the two matrix jobs:
`hermetic gate (Python 3.12)` and `hermetic gate (Python 3.13)`.

## Real backend job (`.github/workflows/real-backends.yml`)

Runs on pull requests to `main`, manual `workflow_dispatch`, and the weekly
Monday 03:00 UTC schedule. Pull-request runs are skipped for forked heads;
the required `source-branch` check rejects those pull requests. It installs:

- uv 0.11.17 with Python 3.13;
- OpenJDK 27 (Temurin) for Nagini;
- the pinned development backends via `scripts/install-dev-backends.sh`:
  CrossHair 0.0.119 and Touchstone 1.62.0 from `uv.lock`, ESBMC 9.0.2
  verified against its pinned SHA-256, and Nagini 1.3.1 in an isolated
  `uv tool` environment.

It then runs `scripts/install-dev-backends.sh --check`,
`uv run python scripts/run_real_backends.py` and
`uv run python scripts/run_backend_corpus.py --real`, and uploads
`artifacts/backend-corpus/` for 14 days. The corpus job fails on any
forbidden `proved`, unstable status across the two runs, CPython replay
failure or wall time above 15 minutes per run.

The required checks on pull requests to `main` are the hermetic Python 3.12
and 3.13 jobs, `source-branch`, `release-metadata` and `real-backends`.

## Branch policy checks (`.github/workflows/branch-policy.yml`)

Runs on pull requests targeting `main` for `opened`, `reopened`,
`synchronize` and `edited`. It exposes two required jobs:

- `source-branch`: accepts only `head_ref == dev` from the same repository
  `flouffy0/pyprove`; fork pull requests and other head branches fail.
- `release-metadata`: checks that the `pyproject.toml` version is not
  already tagged and that `CHANGELOG.md` has a heading for that version.

## Release workflow (`.github/workflows/release.yml`)

Runs on pushes to `main` after a dedicated `dev -> main` release pull request
is rebase-merged, plus manual `workflow_dispatch` on `main`. The job uses
the GitHub environment `pypi` and requests `contents: write` and
`id-token: write` only for the release job. It:

1. reads `project.version` from `pyproject.toml`;
2. builds the `pyprove` wheel and sdist with `uv build`;
3. creates annotated tag `v<version>` if absent, fails if it points to a
   different commit, and treats an existing matching tag as idempotent;
4. creates the GitHub Release with the wheel and sdist assets if absent;
5. publishes to PyPI with `pypa/gh-action-pypi-publish@release/v1` and
   Trusted Publishing only when that version is not already on PyPI;
6. resets `dev` to the `main` release commit after the release attempt so
   both branches stay on the same linear history; this uses the
   `pyprove-dev-sync` deploy-key bypass on the `dev` ruleset only.

Trusted Publishing prerequisites on PyPI for project `pyprove`:

- owner: `flouffy0`;
- repository: `pyprove`;
- workflow filename: `release.yml`;
- environment: `pypi`.

No PyPI token or password secret is stored in the repository. The GitHub
`pypi` environment is restricted to the `main` branch and release tags.

## Supply-chain hardening

GitHub Actions are pinned to full commit SHAs with version comments.
`.github/dependabot.yml` monitors `uv` dependencies and GitHub Actions weekly
against `dev`. Vulnerability alerts, Dependabot security updates, secret
scanning, secret scanning push protection and private vulnerability reporting
are enabled on the public repository.

## Local verification and limitations

The local equivalents are:

```sh
scripts/check-gates.sh
scripts/install-dev-backends.sh --check
scripts/check-gates.sh --real-backends
```

Remote GitHub Actions execution is verified separately in the release
verification evidence under `artifacts/github/`.
