#!/usr/bin/env bash
# Development helper: check tool presence and run the real backend smoke test.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"
exec uv run python scripts/run_real_backends.py "$@"
