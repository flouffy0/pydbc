# Feedback template

Use this template to report reproducible pyprove feedback. Copy it into an
issue or discussion and replace each placeholder. Do not include secrets,
tokens, passwords, private keys, private source code or internal hostnames.
Redact or replace private paths and code before posting.

## Version and environment

- pyprove version:
- Python version and operating system:
- Installation method (uv, pip, source checkout):
- Backend adapter ID and version:
- Contract frontend used (pyprove v2 / icontract / deal):

## Command

- Exact command run, including flags:
- Working directory (relative path only):
- Expected exit code:
- Actual exit code:

## Expected and actual behaviour

- Expected:
- Actual:
- Minimal sanitized reproduction steps or public snippet:

## Sanitized configuration

Paste only the relevant configuration with paths and private values removed.

```toml
[tool.pyprove]
# sanitized configuration
```

Checklist before posting:

- [ ] No secrets, tokens, credentials or private keys.
- [ ] No private source code or internal URLs.
- [ ] Absolute paths replaced with placeholders such as <repo>.

## Artifact JSON or SARIF

Attach or paste a minimal redacted artifact. If the output is large, include
the summary counts and the first failing obligation.

```json
{
  "schema": "pyprove.verification.v1",
  "summary": {},
  "obligations": []
}
```

- Artifact format: manifest JSON / verification JSON / SARIF / human report
- Redactions applied:

## Statuses

Report statuses exactly as emitted. Do not upgrade or round them.

- Statuses observed (proved, bounded_proved, runtime_only, trusted,
  uncontracted, failed, no_counterexample, unknown, unsupported, error):
- Relevant diagnostics or rule IDs (for example PYPROVE-...):
- Provenance (fresh or cache) and whether --fresh or --no-cache was used:
- If failed or no_counterexample: privacy-safe witness summary:
