# Statuses, guarantee scope and gates

Every obligation result has one closed status:

| Status | Meaning | Satisfies strict `proved` gate |
| --- | --- | --- |
| `proved` | Unbounded proof with complete Python guarantee scope, no bounds, no assumptions, no trusted items | Yes |
| `bounded_proved` | Checked only within explicit bounds | No |
| `runtime_only` | Runtime check only | No |
| `trusted` | Depends on assumptions or trusted items | No |
| `uncontracted` | Function without a contract | No |
| `failed` | Counterexample or violated obligation | No |
| `unknown` | Inconclusive, timeout or incomplete evidence | No |
| `unsupported` | Outside the v2 subset or adapter capability set | No |
| `error` | Protocol, tool, configuration or infrastructure failure | No |

## Python guarantee scope

A `proved` result must carry a complete `guarantee_scope`:

- `termination`: `proved`
- `exceptions`: `modeled` or `none`
- `integers`: `exact`
- `floats`: `ieee754`, `exact` or `none`
- `aliasing`: `modeled` or `none`
- `mutation`: `modeled` or `none`
- `environment`: `closed`
- `python_version` and `platform`: non-empty known values

The core conservatively downgrades evidence: a bounded adapter or non-empty
bounds become `bounded_proved`; assumptions or trusted items become
`trusted`; a missing or incomplete scope becomes `unknown`. Unknown status
tokens are protocol errors, never inferred from exit codes.

## Multi-prover aggregation

When an obligation has multiple configured backend candidates, each candidate
produces one attempt with its own diagnostics, provenance and backend
metadata. Attempts are always ordered by the configured candidate order, never
by completion order. A candidate qualifies as complete `proved` only when its
status is `proved`, its `guarantee_scope` is complete, it has no bounds,
no assumptions and no trusted items.

Aggregation is fail-closed:

1. Any `failed` attempt makes the obligation `failed`. If another attempt
   was complete `proved`, the aggregate also emits
   `PYPROVE-BACKEND-CONFLICT`.
2. Otherwise any `error` attempt makes the obligation `error`, with the
   same conflict diagnostic when another attempt was complete `proved`.
3. Otherwise the first complete `proved` attempt in candidate order makes
   the obligation `proved` and is the deterministic winner.
4. Otherwise the strongest insufficient attempt is used by documented
   precedence: `trusted` > `bounded_proved` > `runtime_only` >
   `unknown` > `unsupported`.

All attempts remain attached to the evidence and appear in JSON, human and
SARIF reports. No combination of partial, bounded, trusted or runtime-only
attempts can become `proved`, and the strict gate above is unchanged.

## Strict gate

`pyprove verify` defaults to the strict `proved` gate. Zero selected
obligations fails the gate. The gate evaluates the full selected set even when
the report uses the default `unsatisfied` view. Human and JSON output show
only non-`proved` obligations by default; `--all` shows every obligation.
Summary counts always cover all statuses over the full set.

Exit codes: `0` all selected obligations are `proved` and rules pass; `1`
an obligation or rule failed; `2` usage, configuration, extraction or
preflight failure.

## Human verification reports

Human output is an explanatory, width-aware ASCII report (40, 80 or 120
columns). It starts with a `PASS` or `FAIL` header, gate summary, status
counts and deterministic counters (`cache: hits=... fresh=... adapter_spawns=...`).
Each selected obligation is rendered as one block with status, item path,
provenance, source location, canonical clause text from the manifest,
diagnostics, per-candidate attempts, conflict summary when candidates
disagree, and actionable hints derived from the status and diagnostic codes.
Rule, preflight and extraction diagnostics are rendered separately.

Adapter diagnostics are enriched with the obligation record location
(`path`, `line`, `column`, `function_id`, `obligation_id`) when the
adapter omits them, and may carry optional structured `witness` and
`details` objects. Old diagnostic payloads without those fields remain
valid, and `proved` never requires them.

JSON and SARIF reports stay deterministic, timestamp-free and color-free.
`pyprove verify --color auto|always|never` (default `auto`) controls only
human output: `auto` enables 8 basic ANSI colors when stdout is a TTY,
`TERM` is not `dumb` and `NO_COLOR` is unset; `FORCE_COLOR` forces color
when `NO_COLOR` is unset; `NO_COLOR` wins over `FORCE_COLOR`. Every
status word, marker and diagnostic stays readable without color.
