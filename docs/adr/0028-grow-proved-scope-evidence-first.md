# ADR pyprove/0028: Grow proved scope evidence-first on Touchstone and Nagini

---
id: pyprove/0028
title: Expand real proved coverage evidence-first on Touchstone and Nagini, starting with a realistic typed-kernel corpus
status: accepted
date: 2027-01-02
decided_by: owner (conversation 2027-01-02)
---

## Problem
Proved scope is narrow scalar arithmetic (docs/backends.md:217-253); corpus is
minimal scalar fixtures. Real typed Python uses lists/strings/optionals/
dataclasses/methods and hits unsupported quickly.

## Criteria
1. More realistic pure typed functions proved. 2. CI-tolerable runtime.
3. Reproducible corpus evidence. 4. Fits adapter boundaries.

## Options
- A: Probe candidates on pinned Touchstone/Nagini and lower only evidence-
  backed patterns. Chosen.
- B: Pivot to CrossHair only. Rejected: abandons proved differentiator (now
  combined with ADR-0030 instead of removed).
- C: In-house VC/SMT. Rejected: unbounded/new soundness burden.

## Decision
A.

## Rules
- must: every newly advertised proved construct has a positive proved corpus
  case plus negative refuted case and regenerated matrix artifacts.
- must: unsupported/bounded/trusted never resolve to proved; gates fail closed.
- must not: modify lowerings without positive and negative corpus replay.

## Check
scripts/run_backend_corpus.py --real and --stub zero forbidden proved/mismatch.

## Consequences
Touchstone/Nagini stay primary proved pair; rejected candidates documented.

## Revisit when
probe finds a sound maintained backend beyond them or runtime exceeds CI budget.
