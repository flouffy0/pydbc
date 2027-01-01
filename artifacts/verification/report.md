# Verification report

- Date (fixed): 2026-12-31
- Host: Linux-7.3.11-arch1-2-x86_64-with-glibc2.44
- Python: 3.13.13
- Environment: PYTHONHASHSEED=0, TZ=UTC, LC_ALL=C.UTF-8, PYPROVE_TODAY=2026-12-31
- Adapter: hermetic mock adapter (fixture only, not a real proof engine)

## Scenarios and observed results

- manifest command returned pyprove.manifest.v2 with two contracted functions
- cold verify passed with fresh proved evidence
- warm verify reused cache and started zero adapter processes
- body-only change re-proved app.double and reused app.square
- contract change invalidated dependent obligations
- pytest-like default human output saved for the warm proved fixture
- detailed human output saved for the warm proved fixture
- protected rule failure returned exit 1 with PYPROVE-RULE-FAILED
- unchanged non-proved obligation re-ran and did not use cache skip
- SARIF output saved and parsed with version 2.1.0
- preflight failure returned exit 2 with diagnostics

## Artifacts

- manifest.json
- verify-cold.json
- verify-warm.json
- verify-change.json
- verify-contract-change.json
- verify-human.txt
- verify-detailed.txt
- rules-fail.json
- verify-nonproved.json
- verify.sarif
- preflight-fail.txt
- cli-transcript.jsonl
- report.md

The pyprove CLI was invoked directly as python -m pyprove. This hermetic run uses the mock adapter for deterministic artifacts; pinned real backend evidence is in docs/research/backend-corpus-matrix.md.
