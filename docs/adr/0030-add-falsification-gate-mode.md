# ADR pyprove/0030: Add explicit no-counterexample falsification gate mode distinct from proved

---
id: pyprove/0030
title: Add an explicit no-counterexample falsification gate mode with its own honest status, keeping proved as the strict default
status: accepted
date: 2027-01-02
decided_by: owner (conversation 2027-01-02)
---

## Problem
Outside the narrow proved fragment users receive only `unknown`/`unsupported`;
CrossHair clean runs map to `unknown` (docs/backends.md:203-209), so pyprove
gives no actionable CI value for most typed Python. Treating clean symbolic
runs as proved would be dishonest; hiding falsification loses the broad user
base needed for community usefulness.

## Criteria
1. Broad typed Python gets actionable verdicts. 2. Honest semantics; no
`proved` inflation. 3. Strict `--require proved` behavior unchanged. 4. Cache,
multi-backend aggregation and reports stay deterministic.

## Options
- A: Add `no_counterexample` status and explicit `--require no-counterexample`
  gate mode; CrossHair clean exit maps to `no_counterexample`; fail on
  `failed`/`error`; `proved` still passes and remains distinct; non-proved
  evidence never cached. Chosen.
- B: Keep proved-only gate and only document CrossHair separately. Rejected:
  most users get no verdict.
- C: Map clean CrossHair runs to `proved` or default to falsification gate.
  Rejected: violates honest evidence.

## Decision
A.

## Rules
- must: `no_counterexample` is a distinct status and never serializes or
  renders as proved; strict gate `--require proved` unchanged.
- must: in no-counterexample mode, `failed` and `error` fail the gate,
  `proved` and `no_counterexample` pass, `unknown`/`unsupported`/`bounded_proved`
  /`trusted`/`runtime_only`/`uncontracted` never pass, zero obligations fail.
- must: non-proved evidence is never written to or reused from cache.
- must not: let `no_counterexample` satisfy a `proved` requirement or combine
  with failed/error attempts into a pass.

## Check
Status/gate/report/cache tests in items 2330-2335; docs statuses test.

## Consequences
New status token in reports/SARIF; CrossHair adapter output changes from
`unknown` to `no_counterexample` on clean runs; new CLI/gate mode and docs.
Users must opt into falsification mode explicitly.

## Revisit when
a backend provides machine-checked proof for broader constructs.
