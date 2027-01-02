# ADR pyprove/0031: Two-tier product scope combining proved kernels and broad falsification

---
id: pyprove/0031
title: Scope pyprove as two tiers: strict proved kernels plus broad honest falsification/contract testing, with proof expansion evidence-first
status: accepted
date: 2027-01-02
decided_by: owner (conversation 2027-01-02)
---

## Problem
The 10/10 path requires usefulness beyond pure scalar kernels; yet proved
expansion is constrained by external backends (docs/v2-coverage.md:23-38,
docs/backends.md:217-253). Building an in-house verifier is out of scope, and
remaining proved-only caps adoption.

## Criteria
1. Utility for typical typed Python. 2. Preserves proved differentiator.
3. Bounded engineering/soundness burden. 4. Evidence-based claims.

## Options
- A: Two explicit tiers: (1) strict proved kernels via Touchstone/Nagini
  evidence-first expansion; (2) explicit falsification/contract-testing via
  CrossHair and runtime contracts for broader typed code, never labelled
  proved. Chosen.
- B: Proved-only narrow oracle. Rejected: caps community at ~4-5/10.
- C: Pivot to CrossHair-only contract testing. Rejected: discards honest proved
  niche and orchestration.
- D: Build in-house VC/SMT. Rejected for this plan; may be evaluated by
  research item 2360 and requires new ADR.

## Decision
A.

## Rules
- must: every verdict/claim names its tier/evidence status; no falsification
  result may be reported as proved.
- must: proof-tier expansion stays evidence-first (ADR-0028) and backend
  adapters remain external.
- must not: add a runtime/prover dependency to base pyprove or weaken strict
  gate.

## Check
Falsification example tests, status/gate tests, corpus evidence; no proved
claim from CrossHair.

## Consequences
Product/docs expose two clearly labelled modes; CrossHair becomes first-class
for broad code; proof tier stays honest niche.

## Revisit when
research item 2360 shows a viable broader proof backend.
