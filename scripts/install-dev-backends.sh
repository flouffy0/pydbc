#!/usr/bin/env bash
# Development-only installer. Production installs of pydbc never download or
# require any proof backend; users configure only the backends they choose.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

echo "== Python backends in the dev environment (CrossHair, Touchstone) =="
uv sync

if ! command -v ~/.local/bin/esbmc >/dev/null 2>&1 && ! command -v esbmc >/dev/null 2>&1; then
  echo "== Installing ESBMC v9.0.2 into ~/.local/opt/esbmc =="
  mkdir -p ~/.local/opt/esbmc ~/.local/bin
  curl -fL --retry 3 -o /tmp/esbmc-linux.zip \
    https://github.com/esbmc/esbmc/releases/download/v9.0.2/esbmc-linux.zip
  rm -rf ~/.local/opt/esbmc
  unzip -q /tmp/esbmc-linux.zip -d ~/.local/opt/esbmc
  ln -sf ~/.local/opt/esbmc/release/bin/esbmc ~/.local/bin/esbmc
else
  echo "== ESBMC already present =="
fi

if ! command -v ~/.local/bin/nagini >/dev/null 2>&1 && ! command -v nagini >/dev/null 2>&1; then
  echo "== Installing Nagini in an isolated uv tool environment (z3-solver 4.8.7) =="
  uv tool install --python 3.13 nagini
else
  echo "== Nagini already present =="
fi

echo "== Installed versions =="
uv run crosshair check --help >/dev/null && echo "crosshair: present"
uv run touchstone --version
( command -v esbmc || echo ~/.local/bin/esbmc ) | tail -1
( command -v nagini || echo ~/.local/bin/nagini ) | tail -1
echo "Run the real backend smoke test with: uv run python scripts/run_real_backends.py"
