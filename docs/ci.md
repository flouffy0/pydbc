# Continuous integration

This repository contains two GitHub Actions workflow definitions under
`.github/workflows/`. The checkout currently has no git remote and no push
has been approved, so **the workflows have only been reviewed statically and
locally; remote GitHub execution is unverified and has not run**.

## Hermetic CI (`.github/workflows/ci.yml`)

Runs on pushes, pull requests and manual dispatch for Python 3.12 and 3.13.
It pins uv 0.11.17, installs the Python toolchain for the matrix entry and
runs:

```sh
scripts/check-gates.sh
```

The workflow has no step that downloads ESBMC, Nagini, Java or any external
proof binary. The gate itself runs `uv sync --locked`, ruff format/check, ty,
pytest, the benchmark contract test, `scripts/run_verification.py`, `uv build`
and `scripts/check_production_install.py`. The production-install check builds
the wheel and verifies an isolated offline venv contains only the
`pydbc-contracts` distribution, no backend or solver distribution, and all
five lazy adapter entry points.

## Opt-in real backend job (`.github/workflows/real-backends.yml`)

Runs only on manual `workflow_dispatch` or the weekly Monday 03:00 UTC
schedule (never on push or pull request). It installs:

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

## Local verification and limitations

The local equivalents are:

```sh
scripts/check-gates.sh
scripts/install-dev-backends.sh --check
scripts/check-gates.sh --real-backends
```

Before a remote is added and a push is approved, only these local checks and
static YAML review are available. No claim of successful remote CI is made.
