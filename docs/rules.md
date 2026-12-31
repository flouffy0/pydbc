# Project rules and protected modules

```toml
[tool.pyprove.rules]
uncontracted = "ignore"   # ignore | warn | error
unproved = "warn"
failed = "error"          # optional per-status override

[[tool.pyprove.overrides]]
include = ["src/app/**", "src/core.py"]
exclude = ["src/app/_generated/**"]
[tool.pyprove.overrides.rules]
uncontracted = "error"
unproved = "error"
trusted = "error"
bounded_proved = "error"
unknown = "error"
unsupported = "error"
```

Rules are evaluated against the current policy even for cached evidence.
Overrides are applied in order; later matching overrides win; override rules
win over global rules. `include` and `exclude` use POSIX-style globs where
`**` matches any tail.

## Semantics

- `uncontracted` emits one diagnostic per eligible top-level function without a
  contract.
- An obligation with a non-`proved` status uses its per-status rule when
  configured, otherwise `unproved`.
- A strict override (any `error` rule) that matches zero functions emits
  `PYPROVE-RULE-ZERO-SCOPE`; one that matches functions but zero obligations
  emits `PYPROVE-RULE-ZERO-OBLIGATIONS`. A gate cannot pass vacuously.
- `failed`, `bounded_proved`, `trusted`, `unknown`, `unsupported`,
  `runtime_only`, `error` and `uncontracted` never satisfy the strict
  `proved` gate.
- Static specification-strength checks reject `requires False`,
  `ensures True`, and simple contradictory numeric preconditions with
  `PYPROVE-VACUITY-*` diagnostics.
- `pyprove diff --base OLD_MANIFEST [--approvals FILE]` reports contract changes
  and fails on weakening unless the function/item is named in an approval record
  with schema `pyprove.approvals.v1` and an owner/reason.

## Baselines

A baseline file with schema `pyprove.baseline.v1` can suppress matching rule
diagnostics during migration. Every entry requires `code`, `path`, `owner`,
`expires` (YYYY-MM-DD) and `reason`, with optional `obligation_id` and
`function_id`. Expired entries fail closed with `PYPROVE-BASELINE-EXPIRED`.
New violations not in the baseline remain errors. A baseline never overrides
the strict obligation gate.

## Test retirement

`pyprove retirement validate FILE` checks a `pyprove.retirement.v1` record: test
node id, obligation ids, proof evidence, vacuity evidence, mutation evidence,
owner and explicit `approved: true`. It validates only; no command deletes a
test.
