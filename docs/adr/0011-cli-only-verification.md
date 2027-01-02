# ADR pyprove/0011: CLI-only verification and removal of the optional MCP wrapper

---
id: pyprove/0011
title: CLI-only verification and removal of the optional MCP wrapper
status: accepted
date: 2026-12-31
decided_by: owner (2026-12-31)
source: ~/.opencode/plan/plan-2026-12-31-pydbc-v0-3-proof-coverage.md
---

Historical record migrated in item-2302 from the source plan, which uses the
former pydbc package name. Only the recorded historical content is preserved;
missing standard sections are marked not recorded rather than reconstructed.

## Problem
Context: v0.2 introduced an optional thin MCP wrapper (pydbc-mcp,
src/pydbc/mcp_server.py) and routed hermetic verification and real corpus
evidence through it. The owner judged the wrapper unnecessary because every
manifest, verify and rules scenario can be exercised directly with the pydbc
CLI, leaving an extra protocol surface to document, test and maintain.

## Criteria
Not recorded in the historical source.

## Options
Not recorded in the historical source.

## Decision
Remove the optional MCP wrapper, its pydbc-mcp entry point, its docs and its
tests; migrate scripts/run_verification.py and scripts/run_backend_corpus.py to
invoke python -m pydbc directly and regenerate verification and corpus
transcripts as cli-transcript.jsonl. The CLI remains the single user and
verification interface; the core, protocol, statuses and strict gate are
unchanged.

## Rules
No separate Rules section exists in the historical source; the Decision is
binding as written.

## Check
Historical evidence is recorded in the source plan; no separate Check section
exists in the source.

## Consequences
pyproject.toml, verification scripts, artifacts, docs and docs tests no longer
mention MCP; the MCP-wrapper test file is removed with the deleted feature
while all other tests remain. No new dependency or public compatibility promise
is added.

Affected paths/packages/APIs/data: pyproject.toml, src/pydbc/mcp_server.py,
tests/mcp/, tests/verification/, tests/docs/test_docs.py,
scripts/run_verification.py, scripts/run_backend_corpus.py, artifacts/,
docs/mcp.md, docs/verification.md, docs/backends.md,
docs/research/backend-corpus-matrix.md, docs/v0-verdict.md, docs/ci.md,
AGENTS.md, CHANGELOG.md.

## Revisit when
Not recorded in the historical source.
