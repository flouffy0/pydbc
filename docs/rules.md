# Project rules and protected modules

```toml
[tool.pydbc.rules]
uncontracted = "ignore"   # ignore | warn | error
unproved = "warn"
failed = "error"          # optional per-status override

[[tool.pydbc.overrides]]
include = ["src/app/**", "src/core.py"]
exclude = ["src/app/_generated/**"]
[tool.pydbc.overrides.rules]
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
  `PYDBC-RULE-ZERO-SCOPE`; one that matches functions but zero obligations
  emits `PYDBC-RULE-ZERO-OBLIGATIONS`. A gate cannot pass vacuously.
- `failed`, `bounded_proved`, `trusted`, `unknown`, `unsupported`,
  `runtime_only`, `error` and `uncontracted` never satisfy the strict
  `proved` gate.
- Static specification-strength checks reject `requires False`,
  `ensures True`, and simple contradictory numeric preconditions with
  `PYDBC-VACUITY-*` diagnostics.
- `pydbc diff --base OLD_MANIFEST [--approvals FILE]` reports contract changes
  and fails on weakening unless the function/item is named in an approval record
  with schema `pydbc.approvals.v1` and an owner/reason.

## Baselines

A baseline file with schema `pydbc.baseline.v1` can suppress matching rule
diagnostics during migration. Every entry requires `code`, `path`, `owner`,
`expires` (YYYY-MM-DD) and `reason`, with optional `obligation_id` and
`function_id`. Expired entries fail closed with `PYDBC-BASELINE-EXPIRED`.
New violations not in the baseline remain errors. A baseline never overrides
the strict obligation gate.

## Test retirement

`pydbc retirement validate FILE` checks a `pydbc.retirement.v1` record: test
node id, obligation ids, proof evidence, vacuity evidence, mutation evidence,
owner and explicit `approved: true`. It validates only; no command deletes a
test.
