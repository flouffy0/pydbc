#!/usr/bin/env bash
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

for tool in crosshair esbmc nagini touchstone z3 cvc5; do
  if command -v "$tool" >/dev/null 2>&1; then
    echo "present: $tool -> $(command -v "$tool")"
  else
    echo "missing: $tool"
  fi
done

echo "Run the hermetic conformance and adapter tests:"
echo "  uv run pytest tests/conformance tests/e2e -q"
echo "Real proved backend is intentionally disabled until the bake-off passes."
