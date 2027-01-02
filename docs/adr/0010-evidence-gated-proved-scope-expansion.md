# ADR pyprove/0010: Evidence-gated per-adapter proved scope expansion

---
id: pyprove/0010
title: Evidence-gated per-adapter proved scope expansion
status: accepted
date: 2026-12-31
decided_by: owner (2026-12-31)
source: ~/.opencode/plan/plan-2026-12-31-pydbc-v0-3-proof-coverage.md
---

Historical record migrated in item-2302 from the source plan, which uses the
former pydbc package name. Only the recorded historical content is preserved;
missing standard sections are marked not recorded rather than reconstructed.

## Problem
Context: v0.2 excluded old(...), division/modulo and floats from Touchstone and
division/modulo plus min/max from Nagini. The pinned Touchstone 1.62.0 trust
base documents Rocq-checked old, exact floor division/modulo and IEEE-754
floating point, and real checks on 2026-12-31 proved true and refuted false
contracts in those fragments. Nagini 1.3.1 issue 327 confirms soundness
failure only for negative divisors; real checks proved true Python floor/mod
results with positive literal divisors and failed false ones, and proved
two-argument integer min/max in about 12 s. Touchstone strings remain limited
to the SMT-LIB alphabet U+0000..U+2FFFF, and Nagini still lacks faithful
floats/strings and rejects three-argument min/max.

## Criteria
Not recorded in the historical source.

## Options
Not recorded in the historical source.

## Decision
Expand proved scope only on evidence-backed segments: Touchstone may report
proved for old(param), exact floor division/modulo, true division and IEEE-754
floats while strings stay unsupported; Nagini may report proved for
ast.FloorDiv/ast.Mod with a positive int literal divisor and two-argument
integer min/max while ast.Div, floats, strings, other divisors and other
min/max shapes stay unsupported. Every future re-enabling requires positive
and negative tests plus a fresh real corpus matrix.

## Rules
No separate Rules section exists in the historical source; the Decision is
binding as written.

## Check
Historical evidence is recorded in the source plan and backend corpus
artifacts referenced by it; no separate Check section exists in the source.

## Consequences
Adapter structural gates and corpus expectations change; no protocol or scope
schema change is needed; excluded constructs return explicit unsupported
diagnostics before tool invocation; docs and evidence must record the exact
remaining boundaries.

Affected paths/packages/APIs/data: src/pydbc/adapters/_harness.py,
src/pydbc/adapters/touchstone.py, src/pydbc/adapters/nagini.py,
tests/e2e/test_adapters.py, tests/fixtures/backends/corpus/,
tests/backends/test_corpus_runner.py, artifacts/backend-corpus/,
docs/backends.md, docs/research/backend-bakeoff.md,
docs/research/backend-corpus-matrix.md, docs/v0-3-coverage.md.

## Revisit when
Not recorded in the historical source.
