# ADR pyprove/0012: Semantics-preserving Nagini lowering for min/max arity and negative literal divisors

---
id: pyprove/0012
title: Semantics-preserving Nagini lowering for min/max arity and negative literal divisors
status: accepted
date: 2026-12-31
decided_by: owner (2026-12-31)
source: ~/.opencode/plan/plan-2026-12-31-pydbc-v0-4-nagini-lowering.md
---

Historical record migrated in item-2302 from the source plan, which uses the
former pydbc package name. Only the recorded historical content is preserved;
missing standard sections are marked not recorded rather than reconstructed.

## Problem
Context: After v0.3, Nagini 1.3.1 still returned a translation failure for
three-argument min/max and its rendering of negative divisors carries the
soundness bug documented in issue 327. Real probes on 2026-12-31 showed that
nested min(min(x,y),z) and max(max(x,y),z) verify true contracts and refute
false ones in about 10-12 s. For positive k, Python integer semantics give
a // (-k) == (-a) // k and a % (-k) == a + k * ((-a) // k); both rewritten
forms proved true contracts and refuted false contracts with Nagini's
positive-divisor model, while float and true-division probes still failed and
remain excluded.

## Criteria
Not recorded in the historical source.

## Options
Not recorded in the historical source.

## Decision
For Nagini only, rewrite min/max calls with at least two integer-valued
arguments into left-nested binary calls, and rewrite floor/modulo by a negative
integer literal divisor into the exact positive-divisor expressions (including
simple-name augmented assignments) in function bodies and contract expressions.
Keep the structural gate fail-closed for zero/variable/non-literal/true-division
divisors, one-argument or non-integer min/max, floats and strings. No core,
protocol, scope schema or Touchstone change is needed.

## Rules
No separate Rules section exists in the historical source; the Decision is
binding as written.

## Check
Historical evidence is recorded in the source plan; no separate Check section
exists in the source.

## Consequences
The generated Nagini harness differs from source by these semantics-preserving
rewrites; synthetic AST nodes stay location-fixed and unparsed correctly.
Corpus expectations and documentation change; excluded constructs still return
explicit unsupported diagnostics before tool invocation. Future widening
requires fresh positive/negative real probes and corpus evidence.

Affected paths/packages/APIs/data: The source plan records the affected Nagini
harness, corpus, tests, artifacts and docs; the original affected-paths line is
not preserved in the extracted plan excerpt.

## Revisit when
Not recorded in the historical source.
