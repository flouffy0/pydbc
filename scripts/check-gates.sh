#!/usr/bin/env bash
# Reproducible local gate for pyprove.
# Base mode is hermetic: no real proof backend is downloaded or exercised.
# --real-backends additionally checks the pinned development tools and runs
# the real smoke test and backend corpus (never used by production installs).
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

usage() {
  cat <<'EOF'
Usage: scripts/check-gates.sh [--real-backends]

Runs the local gate:
  uv sync --locked
  ruff format --check, ruff check, ty check
  pytest suite and benchmark contract test
  verification artifact script
  wheel/sdist build
  production-install isolation check

With --real-backends, also checks pinned development tool versions and runs
scripts/run_real_backends.py and scripts/run_backend_corpus.py --real.
EOF
}

real_backends=0
case "${1:-}" in
  "")
    ;;
  --real-backends)
    real_backends=1
    ;;
  -h|--help)
    usage
    exit 0
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
if [ "$#" -gt 1 ]; then
  usage >&2
  exit 2
fi

step() {
  printf '\n== %s ==\n' "$1"
}

step "uv sync --locked"
uv sync --locked

step "ruff format --check"
uv run ruff format --check .

step "ruff check"
uv run ruff check .

step "ty check"
uv run ty check

step "pytest"
uv run pytest -q

step "benchmark contract test"
uv run pytest benchmarks/test_benchmark_contract.py -q

step "verification artifacts"
uv run python scripts/run_verification.py

step "build"
rm -rf dist
uv build

step "production install isolation"
uv run python scripts/check_production_install.py

if [ "$real_backends" = "1" ]; then
  step "pinned dev backend check"
  scripts/install-dev-backends.sh --check

  step "real backend smoke test"
  uv run python scripts/run_real_backends.py

  step "real backend corpus"
  uv run python scripts/run_backend_corpus.py --real
fi

printf '\nall gates passed\n'
