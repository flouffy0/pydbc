# ADR pyprove/0015: Guarded positive variable integer divisors in the Nagini proved subset

---
id: pyprove/0015
title: Guarded positive variable integer divisors in the Nagini proved subset
status: accepted
date: 2026-12-31
decided_by: owner (2026-12-31)
source: ~/.opencode/plan/plan-2026-12-31-pydbc-v0-6-variable-divisors.md
---

Historical record migrated in item-2302 from the source plan, which uses the
former pydbc package name. Only the recorded historical content is preserved;
missing standard sections are marked not recorded rather than reconstructed.

## Problem
Context: After v0.4, Nagini 1.3.1 still rejects all variable floor/modulo
divisors in the structural gate to avoid issue 327 (Euclidean semantics for
negative divisors unsound relative to Python). Real probes on 2026-12-31
showed that when @requires establishes y > 0 or y >= 1, Nagini proves Python
floor division and modulo identities for negative dividends (for example
x == -7 with result * y <= x < (result + 1) * y for //, and 0 <= result < y
for %) and refutes false postconditions, while unconstrained variable division
fails to verify. The risk is accepting a guard that does not hold at the
division site or in an ensures clause, for example a rebound parameter,
y >= 0, y != 0, a bool/float parameter or a non-Name expression.

## Criteria
Not recorded in the historical source.

## Options
Not recorded in the historical source.

## Decision
For Nagini only, accept floor division and modulo by an ast.Name divisor when
it is an int-annotated parameter, a single @requires comparison proves the
parameter strictly positive using an integer constant (y > c with c >= 0,
y >= c with c >= 1, or reversed c < y / c <= y), and the parameter has no
Store/Del binding anywhere in the target function body. Keep the divisor
expression unchanged and rely on Nagini's positive-divisor model under the
guard. Keep zero/negative/unconstrained variable, expression, non-integer,
rebound and true-division divisors, floats and strings fail-closed with
NAGINI-ARITHMETIC or existing diagnostics. No core, protocol, scope schema or
Touchstone change is needed.

## Rules
No separate Rules section exists in the historical source; the Decision is
binding as written.

## Check
Historical evidence is recorded in the source plan; no separate Check section
exists in the source.

## Consequences
Nagini proved coverage grows for guarded positive variable floor/modulo;
corpus expectations, diagnostics, tests and docs change. The guard matcher is
deliberately syntactic and conservative; future widening requires fresh
positive/negative real probes and corpus evidence.

Affected paths/packages/APIs/data: src/pydbc/adapters/_harness.py,
src/pydbc/adapters/nagini.py, tests/adapters/test_harness.py,
tests/e2e/test_adapters.py, tests/fixtures/backends/corpus/,
tests/backends/test_corpus_runner.py, artifacts/backend-corpus/,
docs/backends.md, docs/research/backend-bakeoff.md,
docs/research/backend-corpus-matrix.md, docs/v0-6-coverage.md, CHANGELOG.md.

## Revisit when
Not recorded in the historical source.
