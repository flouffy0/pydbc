# SARIF output

`pyprove verify --format sarif` emits a deterministic SARIF 2.1.0 document with
one run. The driver is `pyprove` version `0.2.1`. Rule diagnostics become SARIF
results with `ruleId`, `level` (`error` or `warning`), message and physical
location when a path is known. Non-`proved` obligations selected by the view
become error results with a `PYPROVE-<STATUS>` rule id and properties naming the
obligation id and provenance. No timestamps, absolute paths or ANSI escapes are
emitted.


## GitHub code scanning upload

The SARIF document can be uploaded to GitHub code scanning with the recipe in
[ci.md](ci.md#github-code-scanning-sarif-upload). In short, run
`pyprove verify . --format sarif --output pyprove.sarif` and upload
`pyprove.sarif` with the pinned
`github/codeql-action/upload-sarif` action.

Obligations with status `no_counterexample` are emitted with SARIF level
`note`, not `error`. That status is falsification evidence only: it never
satisfies the strict `proved` gate and is never rendered or serialized as
`proved`.

