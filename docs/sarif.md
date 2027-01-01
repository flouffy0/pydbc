# SARIF output

`pyprove verify --format sarif` emits a deterministic SARIF 2.1.0 document with
one run. The driver is `pyprove` version `0.2.1`. Rule diagnostics become SARIF
results with `ruleId`, `level` (`error` or `warning`), message and physical
location when a path is known. Non-`proved` obligations selected by the view
become error results with a `PYPROVE-<STATUS>` rule id and properties naming the
obligation id and provenance. No timestamps, absolute paths or ANSI escapes are
emitted.
