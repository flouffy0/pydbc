# ADR pyprove/0026: Accept established Python contract frontends beside v2

---
id: pyprove/0026
title: Ingest icontract and deal contracts into manifest v2 instead of requiring a pyprove-specific dialect
status: superseded by 0034
date: 2027-01-02
decided_by: owner (conversation 2027-01-02)
---

Superseded by ADR-0034 on 2027-01-02: pyprove v2 is the only contract
frontend, and icontract and deal integration is dropped.

## Problem
pyprove contracts use a unique body-call lambda surface
(src/pyprove/contracts.py:38,46; src/pyprove/spec.py:126-225) parsed by its own
AST extractor. Existing icontract/deal projects must rewrite code to try
pyprove; a fifth contract dialect blocks adoption.

## Criteria
1. Keep existing contracts without rewrite. 2. Honest status semantics
unchanged. 3. Core zero-dependency AST-only. 4. Fits manifest/adapter
boundaries.

## Options
- A: Parse icontract and deal decorators from source AST into manifest v2;
  keep v2 body clauses for loop invariants/quantifiers/variants. Chosen.
- B: Replace v2 with icontract/deal only. Rejected: drops loop features and
  breaks v0.2.
- C: Keep v2 only. Rejected: rewrite barrier remains.

## Decision
A.

## Rules
- must: extraction accepts icontract and deal decorators without importing
  user code or adding runtime dependencies.
- must: translated obligations use the same capability gates, statuses,
  strict gate and evidence model as v2.
- must not: remove v2 clause support or add icontract/deal/CrossHair/solver to
  project dependencies.

## Check
Frontend extraction tests run without icontract/deal installed; production
dependency test keeps dependencies = [].

## Consequences
Extractor gains two frontend parsers; unsupported forms fail closed.

## Revisit when
a third frontend dominates or icontract/deal cannot express a needed clause.
