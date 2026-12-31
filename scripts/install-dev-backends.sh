#!/usr/bin/env bash
# Development-only installer and version check for real proof backends.
# Production installs of pyprove never download or require any proof backend.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$root"

ESBMC_VERSION="9.0.2"
ESBMC_URL="https://github.com/esbmc/esbmc/releases/download/v${ESBMC_VERSION}/esbmc-linux.zip"
ESBMC_SHA256="2bbee873a85f4ba41b769365a1832fe37c1ae3f0d35351c6f004f282e7d1d8a3"
NAGINI_VERSION="1.3.1"
CROSSHAIR_VERSION="0.0.119"
TOUCHSTONE_VERSION="1.62.0"

usage() {
  cat <<'EOF'
Usage: scripts/install-dev-backends.sh [--check]

With no arguments, install the pinned development-only backends:
- CrossHair 0.0.119 and Touchstone 1.62.0 in the uv dev environment (uv.lock);
- ESBMC 9.0.2 release archive verified against its pinned SHA-256;
- Nagini 1.3.1 in an isolated uv tool environment (its own z3-solver).

With --check, verify the installed versions without downloading anything.
EOF
}

mode="install"
case "${1:-}" in
  "")
    ;;
  --check)
    mode="check"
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

python_bin="$root/.venv/bin/python"

resolve_tool() {
  local name="$1"
  if command -v "$name" >/dev/null 2>&1; then
    command -v "$name"
  elif [ -x "$HOME/.local/bin/$name" ]; then
    printf '%s\n' "$HOME/.local/bin/$name"
  else
    return 1
  fi
}

python_package_version() {
  "$python_bin" -c 'import importlib.metadata as m, sys; print(m.version(sys.argv[1]))' "$1" 2>/dev/null || true
}

esbmc_installed_version() {
  local exe
  exe="$(resolve_tool esbmc || true)"
  if [ -z "$exe" ]; then
    return 0
  fi
  "$exe" --version 2>&1 | sed -n 's/^ESBMC version \([^ ]*\).*/\1/p' | head -n 1 || true
}

nagini_installed_version() {
  local exe interpreter
  exe="$(resolve_tool nagini || true)"
  if [ -z "$exe" ]; then
    return 0
  fi
  interpreter="$(head -n 1 "$exe" | sed 's/^#!//' | awk '{print $1}')"
  if [ -z "$interpreter" ] || [ ! -x "$interpreter" ]; then
    return 0
  fi
  "$interpreter" -c 'import importlib.metadata as m; print(m.version("nagini"))' 2>/dev/null || true
}

check_pinned() {
  local failed=0
  if [ ! -x "$python_bin" ]; then
    echo "missing uv environment: $python_bin (run uv sync --locked)" >&2
    return 1
  fi
  local crosshair touchstone esbmc nagini
  crosshair="$(python_package_version crosshair-tool)"
  touchstone="$(python_package_version touchstone-prover)"
  esbmc="$(esbmc_installed_version)"
  nagini="$(nagini_installed_version)"
  if [ "$crosshair" = "$CROSSHAIR_VERSION" ]; then
    echo "crosshair-tool: $crosshair"
  else
    echo "crosshair-tool: expected $CROSSHAIR_VERSION, got ${crosshair:-missing}" >&2
    failed=1
  fi
  if [ "$touchstone" = "$TOUCHSTONE_VERSION" ]; then
    echo "touchstone-prover: $touchstone"
  else
    echo "touchstone-prover: expected $TOUCHSTONE_VERSION, got ${touchstone:-missing}" >&2
    failed=1
  fi
  if [ "$esbmc" = "$ESBMC_VERSION" ]; then
    echo "esbmc: $esbmc"
  else
    echo "esbmc: expected $ESBMC_VERSION, got ${esbmc:-missing}" >&2
    failed=1
  fi
  if [ "$nagini" = "$NAGINI_VERSION" ]; then
    echo "nagini: $nagini"
  else
    echo "nagini: expected $NAGINI_VERSION, got ${nagini:-missing}" >&2
    failed=1
  fi
  return "$failed"
}

if [ "$mode" = "check" ]; then
  if check_pinned; then
    echo "pinned dev backend check passed"
    exit 0
  fi
  echo "pinned dev backend check failed; run scripts/install-dev-backends.sh" >&2
  exit 1
fi

echo "== Python backends in the dev environment (CrossHair, Touchstone) =="
uv sync --locked

required_commands=(curl unzip sha256sum)
for tool in "${required_commands[@]}"; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "missing required installer tool: $tool" >&2
    exit 2
  fi
done

echo "== ESBMC ${ESBMC_VERSION} (${ESBMC_URL}) =="
current_esbmc="$(esbmc_installed_version)"
if [ "$current_esbmc" = "$ESBMC_VERSION" ]; then
  echo "ESBMC ${ESBMC_VERSION} already installed"
else
  work="$(mktemp -d)"
  trap 'rm -rf "$work"' EXIT
  archive="$work/esbmc-linux.zip"
  curl -fL --retry 3 --proto '=https' -o "$archive" "$ESBMC_URL"
  echo "${ESBMC_SHA256}  ${archive}" | sha256sum -c -
  mkdir -p "$work/unpack"
  unzip -q "$archive" -d "$work/unpack"
  mkdir -p "$HOME/.local/opt" "$HOME/.local/bin"
  rm -rf "$HOME/.local/opt/esbmc"
  mv "$work/unpack" "$HOME/.local/opt/esbmc"
  ln -sf "$HOME/.local/opt/esbmc/release/bin/esbmc" "$HOME/.local/bin/esbmc"
  rm -rf "$work"
  trap - EXIT
fi

echo "== Nagini ${NAGINI_VERSION} in an isolated uv tool environment =="
current_nagini="$(nagini_installed_version)"
if [ "$current_nagini" = "$NAGINI_VERSION" ]; then
  echo "Nagini ${NAGINI_VERSION} already installed"
else
  uv tool install --force --python 3.13 "nagini==${NAGINI_VERSION}"
fi

echo "== Installed pinned versions =="
if ! check_pinned; then
  echo "installation finished but pinned version check failed" >&2
  exit 1
fi
echo "Z3 note: z3-solver is installed only transitively in the dev group and"
echo "inside Nagini's isolated uv tool environment; it is never a pyprove dependency."
echo "Run the real backend smoke test with: uv run python scripts/run_real_backends.py"
