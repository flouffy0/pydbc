# ADR pyprove/0016: Full rename to pyprove with deletion of old release artifacts

---
id: pyprove/0016
title: Full rename to pyprove with deletion of old release artifacts
status: accepted
date: 2026-12-31
decided_by: owner (2026-12-31)
source: ~/.opencode/plan/plan-2026-12-31-pydbc-rename-pyprove.md
---

Historical record migrated in item-2302 from the source plan. Only the
recorded historical content is preserved; missing standard sections are marked
not recorded rather than reconstructed.

## Problem
Context: The public repository is flouffy0/pydbc, the distribution is
pydbc-contracts 0.1.0 on PyPI, and imports/CLI/protocol use pydbc. The owner
wants a clean full rename to pyprove: every active surface renamed, no legacy
compatibility alias, version reset to 0.1.0 under the new PyPI project
pyprove, immediate publication, and deletion of the old repository release/tag
and old PyPI project. Availability checked on 2026-12-31: PyPI JSON/simple
for pyprove return 404, TestPyPI returns 404, and GitHub flouffy0/pyprove
returns 404; an unrelated public repository ai4reason/pyprove exists but no
PyPI project pyprove exists. PyPI cannot rename projects, supports owner
deletion only through the UI (permanent and irreversible), and GitHub rename
keeps old URLs redirecting while carrying tags/releases/secrets/rulesets with
the renamed repository.

## Criteria
Not recorded in the historical source.

## Options
Not recorded in the historical source.

## Decision
Rename flouffy0/pydbc to flouffy0/pyprove in place. Rename distribution to
pyprove, version 0.1.0, import package src/pydbc to src/pyprove, CLI to
pyprove, adapter entry points and shim files to
pyprove-adapter-*/pyprove_adapter_*, environment variables to PYPROVE_*,
config tables to [tool.pyprove], cache directory to .pyprove, protocol/schema
IDs and diagnostic prefixes to pyprove, and all docs/tests/scripts/artifacts.
Ship no pydbc compatibility alias. Delete old GitHub Release v0.1.0 and tag
v0.1.0 before the new release. Owner deletes the PyPI pydbc-contracts project
and its trusted publisher, then creates the pending Trusted Publisher for
pyprove (owner flouffy0, repo pyprove, workflow release.yml, environment pypi).
The unrelated PyPI project pydbc is not touched.

## Rules
No separate Rules section exists in the historical source; the Decision is
binding as written.

## Check
Historical evidence is recorded in the source plan; no separate Check section
exists in the source.

## Consequences
This is a breaking rename for existing pydbc imports, config and cache; no
migration alias is provided. Old GitHub URLs redirect unless the old name is
reused, but old release assets/tags are gone. PyPI deletion frees
pydbc-contracts permanently and cannot be undone; the agent must verify 404
before the new project is published. Historical plan files under
~/.opencode/plan remain planning history and are not shipped package content.

Affected paths/packages/APIs/data: flouffy0/pydbc -> flouffy0/pyprove;
.github/workflows/; .github/rulesets/; .github/CODEOWNERS;
scripts/apply-github-rulesets.sh; scripts/check_release_metadata.py;
scripts/check_production_install.py; pyproject.toml; uv.lock;
src/pydbc/ -> src/pyprove/; adapters/*/pydbc_adapter_*.py ->
pyprove_adapter_*.py; adapters/common/; scripts/; tests/; benchmarks/;
schemas/; examples/; artifacts/github/; artifacts/backend-corpus/;
artifacts/verification/; docs/; README.md; CHANGELOG.md; SECURITY.md;
AGENTS.md; GitHub secrets, deploy keys, rulesets, environment pypi; PyPI
projects pydbc-contracts and pyprove.

## Revisit when
Not recorded in the historical source.
