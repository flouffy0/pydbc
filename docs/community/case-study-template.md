# Case study template

Use this template to share a reproducible pyprove case study. Copy it into an
issue or a pull request description and replace each placeholder. Do not
include secrets, credentials, private source code or internal hostnames.

## Project

- Project name or public repository URL:
- Domain and approximate code size:
- Public contact or maintainer handle:

## Contracts frontend

- Frontend used: pyprove v2 / icontract / deal
- Contract style and scope (functions covered, bounds, assumptions):
- Linked public source snippets or repository paths:

## Backend and mode

- pyprove version:
- Backend adapter ID and version (for example touchstone, nagini, crosshair):
- Mode: strict proved gate / falsification (no-counterexample) / mixed
- Configuration profile:

## CI setup

- Host platform and Python version:
- CI provider and job trigger:
- Gate command and exit-code policy:
- Caching or baseline settings:

## Time saved and limits

- Before pyprove: manual review or test effort:
- After pyprove: command time and effort saved:
- Known limits: unsupported constructs, adapter gaps, timeouts, bounds,
  assumptions or trusted items:
- What pyprove did not replace:

## Proof and falsification statuses

Report statuses exactly as emitted. Do not upgrade or round them.

- Statuses observed (proved, bounded_proved, runtime_only, trusted,
  uncontracted, failed, no_counterexample, unknown, unsupported, error):
- Counts per status:
- Main reason a status stayed below proved:
- Witness or counterexample summary for failed or no_counterexample results
  (privacy-safe, no private code):

## Commands and artifacts

- Exact commands run, with working directory and exit codes:
- Artifact links or redacted excerpts (manifest JSON, verification JSON,
  SARIF, human report):
- Reproducibility notes (seed, fixed date, fresh or cached run):

```text
$ uv run pyprove verify --format json
exit code:
```

## Permission to publish

- May pyprove maintainers quote this case study publicly? yes / no
- Approved sections or redactions:
- Attribution name and link to use:
- Date:
