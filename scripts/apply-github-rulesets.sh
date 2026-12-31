#!/usr/bin/env bash
# Apply the versioned pyprove branch rulesets to the GitHub repository.
set -euo pipefail

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
repo="${REPO:-flouffy0/pyprove}"

command -v gh >/dev/null 2>&1 || {
  echo "gh is required" >&2
  exit 2
}
command -v python3 >/dev/null 2>&1 || {
  echo "python3 is required" >&2
  exit 2
}

validate_ruleset() {
  local file="$1"
  python3 -c 'import json, sys; json.load(open(sys.argv[1], encoding="utf-8"))' "$file"
}

apply_ruleset() {
  local name="$1"
  local file="$2"
  validate_ruleset "$file"
  local existing_id
  existing_id="$(gh api "repos/$repo/rulesets" | python3 -c 'import json, sys; name = sys.argv[1]; rows = json.load(sys.stdin); matches = [str(row["id"]) for row in rows if row.get("name") == name]; print(matches[0] if matches else "")' "$name")"
  if [[ -n "$existing_id" ]]; then
    gh api --method PUT "repos/$repo/rulesets/$existing_id" --input "$file" >/dev/null
    printf 'updated ruleset %s (%s)\n' "$name" "$existing_id"
  else
    local created_id
    created_id="$(gh api --method POST "repos/$repo/rulesets" --input "$file" --jq '.id')"
    printf 'created ruleset %s (%s)\n' "$name" "$created_id"
  fi
}

apply_ruleset pyprove-dev "$root/.github/rulesets/dev.json"
apply_ruleset pyprove-main "$root/.github/rulesets/main.json"

gh api "repos/$repo/rulesets" --jq '.[] | [.id, .name, .target, .enforcement] | @tsv'
